import { useCallback, useEffect, useRef, useState } from 'react';
import type { UserPreferences } from '../types/nova';
import { novaApi } from '../services/api';

interface BrowserSpeechRecognitionEvent {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      0: { transcript: string };
    };
  };
}

interface BrowserSpeechRecognitionErrorEvent {
  error: string;
}

interface BrowserSpeechRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((ev: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((ev: BrowserSpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => BrowserSpeechRecognition;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export type VoiceStage = 'idle' | 'listening' | 'transcribing' | 'speaking';

export interface VoiceEngineOptions {
  preferences: UserPreferences;
  aiConfigured: boolean;
  onTranscriptReady: (transcript: string, meta: { provider: string; isExternal: boolean }) => void;
  onDisableWakeWord?: () => void;
}

const ZERO_LEVELS = Array.from({ length: 12 }, () => 0);

function cleanMarkdownForSpeech(raw: string): string {
  return raw
    .replace(/```[\s\S]*?```/g, ' Code block omitted for voice playback. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/[#*_~>|]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 2800);
}

export function useVoiceEngine({
  preferences,
  aiConfigured,
  onTranscriptReady,
  onDisableWakeWord,
}: VoiceEngineOptions) {
  const [stage, setStage] = useState<VoiceStage>('idle');
  const [interimTranscript, setInterimTranscript] = useState('');
  const [audioLevels, setAudioLevels] = useState<number[]>(ZERO_LEVELS);
  const [micActive, setMicActive] = useState(false);
  const [wakeWordListening, setWakeWordListening] = useState(false);
  const [micError, setMicError] = useState<string | null>(null);
  const [activeTtsProvider, setActiveTtsProvider] = useState<string | null>(null);
  const [activeSttProvider, setActiveSttProvider] = useState<string | null>(null);

  const mediaStreamRef = useRef<MediaStream | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioContextRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number>(0);

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const browserFinalTranscriptRef = useRef<string>('');
  const wakeRecognitionRef = useRef<BrowserSpeechRecognition | null>(null);

  const audioElemRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const speakAbortRef = useRef<AbortController | null>(null);
  const stageRef = useRef<VoiceStage>('idle');

  const onTranscriptReadyRef = useRef(onTranscriptReady);
  useEffect(() => {
    onTranscriptReadyRef.current = onTranscriptReady;
  }, [onTranscriptReady]);

  useEffect(() => {
    stageRef.current = stage;
  }, [stage]);

  const browserSttSupported = Boolean(getSpeechRecognitionCtor());
  const browserTtsSupported =
    typeof window !== 'undefined' && typeof window.speechSynthesis !== 'undefined';

  const cleanupCaptureResources = useCallback(() => {
    if (rafRef.current) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = 0;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.onend = null;
        recognitionRef.current.stop();
      } catch {
        // Ignore already stopped recognition
      }
      recognitionRef.current = null;
    }
    if (mediaStreamRef.current) {
      for (const track of mediaStreamRef.current.getTracks()) {
        track.stop();
      }
      mediaStreamRef.current = null;
    }
    if (audioContextRef.current) {
      void audioContextRef.current.close().catch(() => {});
      audioContextRef.current = null;
    }
    setMicActive(false);
    setAudioLevels(ZERO_LEVELS);
  }, []);

  const stopSpeaking = useCallback(() => {
    if (speakAbortRef.current) {
      speakAbortRef.current.abort();
      speakAbortRef.current = null;
    }
    if (audioElemRef.current) {
      audioElemRef.current.pause();
      audioElemRef.current.src = '';
      audioElemRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setActiveTtsProvider(null);
    setAudioLevels(ZERO_LEVELS);
    if (stageRef.current === 'speaking') {
      setStage('idle');
    }
  }, []);

  const stopWakeWord = useCallback(() => {
    if (wakeRecognitionRef.current) {
      try {
        wakeRecognitionRef.current.onend = null;
        wakeRecognitionRef.current.abort();
      } catch {
        // Ignore abort errors
      }
      wakeRecognitionRef.current = null;
    }
    setWakeWordListening(false);
  }, []);

  const stopListening = useCallback(() => {
    const rec = mediaRecorderRef.current;
    if (rec && rec.state !== 'inactive') {
      try {
        rec.stop();
      } catch {
        cleanupCaptureResources();
        setStage('idle');
      }
      return;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // Ignore stop errors
      }
    }
    cleanupCaptureResources();
    if (stageRef.current === 'listening') {
      setStage('idle');
    }
  }, [cleanupCaptureResources]);

  const killMicrophone = useCallback(() => {
    stopWakeWord();
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.ondataavailable = null;
      mediaRecorderRef.current.onstop = null;
      try {
        mediaRecorderRef.current.stop();
      } catch {
        // Ignore
      }
      mediaRecorderRef.current = null;
    }
    cleanupCaptureResources();
    setInterimTranscript('');
    setStage('idle');
    if (preferences.voice_wake_word_enabled) {
      onDisableWakeWord?.();
    }
  }, [cleanupCaptureResources, onDisableWakeWord, preferences.voice_wake_word_enabled, stopWakeWord]);

  const startListening = useCallback(async () => {
    if (!preferences.voice_enabled) {
      setMicError('Voice features are disabled in NOVA Settings.');
      return;
    }
    // Voice interruption (barge-in): immediately stop NOVA speaking when user starts talking
    stopSpeaking();
    stopWakeWord();
    setMicError(null);
    setInterimTranscript('');
    browserFinalTranscriptRef.current = '';

    const SpeechCtor = getSpeechRecognitionCtor();
    const canRecord =
      typeof navigator !== 'undefined' &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof MediaRecorder !== 'undefined';

    if (!canRecord && !SpeechCtor) {
      setMicError(
        'This browser does not expose microphone recording or Web Speech Recognition APIs.',
      );
      return;
    }

    // Start browser speech recognition for live interim transcript
    if (SpeechCtor) {
      try {
        const sr = new SpeechCtor();
        sr.lang = preferences.voice_language || 'en-US';
        sr.continuous = true;
        sr.interimResults = true;
        sr.onresult = (event) => {
          let finalText = '';
          let interimText = '';
          for (let i = 0; i < event.results.length; i += 1) {
            const chunk = event.results[i][0]?.transcript || '';
            if (event.results[i].isFinal) {
              finalText += `${chunk} `;
            } else {
              interimText += chunk;
            }
          }
          if (finalText.trim()) {
            browserFinalTranscriptRef.current = finalText.trim();
          }
          setInterimTranscript(`${finalText}${interimText}`.trim());
        };
        sr.onerror = (ev) => {
          if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
            setMicError('Microphone permission was denied. Allow microphone access in browser settings.');
          }
        };
        sr.start();
        recognitionRef.current = sr;
      } catch {
        // Proceed with MediaRecorder if SpeechRecognition cannot initialize
      }
    }

    if (!canRecord) {
      // Pure browser SpeechRecognition fallback (no MediaRecorder)
      setMicActive(true);
      setStage('listening');
      setActiveSttProvider('Browser Speech Recognition (Local)');
      if (recognitionRef.current) {
        recognitionRef.current.onend = () => {
          const text = browserFinalTranscriptRef.current.trim();
          cleanupCaptureResources();
          setStage('idle');
          if (text) {
            onTranscriptReadyRef.current(text, {
              provider: 'Browser Speech Recognition',
              isExternal: false,
            });
          }
        };
      }
      return;
    }

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      cleanupCaptureResources();
      const name = err instanceof DOMException ? err.name : '';
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
        setMicError(
          'Microphone access was denied. Grant permission in your browser address bar and try again.',
        );
      } else if (name === 'NotFoundError') {
        setMicError('No microphone hardware was detected on this device.');
      } else {
        setMicError('Unable to access microphone. Check Windows privacy & browser permissions.');
      }
      return;
    }

    mediaStreamRef.current = stream;
    setMicActive(true);
    setStage('listening');
    setActiveSttProvider(
      preferences.voice_cloud_processing_enabled && aiConfigured
        ? 'Live Browser + Gemini Audio STT (Zero Retention)'
        : 'Browser Speech Recognition (Local)',
    );

    // Web Audio API Analyser for live waveform + silence detection
    let speechDetected = false;
    let lastSoundTs = performance.now();
    const silenceTimeout = preferences.voice_silence_timeout_ms || 1800;

    try {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      audioContextRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 128;
      source.connect(analyser);

      const freqData = new Uint8Array(analyser.frequencyBinCount);
      const timeData = new Uint8Array(analyser.fftSize);

      const tick = () => {
        if (!mediaStreamRef.current) return;
        analyser.getByteFrequencyData(freqData);
        analyser.getByteTimeDomainData(timeData);

        // Compute 12 frequency bands for NOVA Core waveform
        const bands: number[] = [];
        const stride = Math.max(1, Math.floor(freqData.length / 12));
        for (let i = 0; i < 12; i += 1) {
          let sum = 0;
          for (let j = 0; j < stride; j += 1) {
            sum += freqData[i * stride + j] || 0;
          }
          bands.push(Math.min(1, sum / (stride * 180)));
        }
        setAudioLevels(bands);

        // RMS energy for silence auto-stop
        let sqSum = 0;
        for (let i = 0; i < timeData.length; i += 1) {
          const norm = (timeData[i] - 128) / 128;
          sqSum += norm * norm;
        }
        const rms = Math.sqrt(sqSum / timeData.length);
        const nowTs = performance.now();
        if (rms > 0.032) {
          speechDetected = true;
          lastSoundTs = nowTs;
        } else if (speechDetected && nowTs - lastSoundTs >= silenceTimeout) {
          stopListening();
          return;
        }

        rafRef.current = window.requestAnimationFrame(tick);
      };
      rafRef.current = window.requestAnimationFrame(tick);
    } catch {
      // AudioContext unavailable in restricted environments; continue recording
    }

    // Start MediaRecorder for backend zero-retention transcription when cloud STT is enabled
    const preferredMime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
      ? 'audio/webm;codecs=opus'
      : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';
    const recorder = preferredMime
      ? new MediaRecorder(stream, { mimeType: preferredMime })
      : new MediaRecorder(stream);

    audioChunksRef.current = [];
    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) {
        audioChunksRef.current.push(ev.data);
      }
    };

    recorder.onstop = async () => {
      const recordedBlob = new Blob(audioChunksRef.current, {
        type: recorder.mimeType || 'audio/webm',
      });
      audioChunksRef.current = [];
      mediaRecorderRef.current = null;

      // Capture any live browser transcript before cleanup
      const liveText = browserFinalTranscriptRef.current.trim();
      cleanupCaptureResources();

      // Privacy mode: if cloud speech is disabled, use strictly local browser transcript
      if (!preferences.voice_cloud_processing_enabled) {
        setStage('idle');
        setInterimTranscript('');
        if (liveText) {
          onTranscriptReadyRef.current(liveText, {
            provider: 'Browser Speech Recognition (Local)',
            isExternal: false,
          });
        } else {
          setMicError(
            'No speech detected by browser recognition. Try speaking again or enable Cloud Speech Processing.',
          );
        }
        return;
      }

      // If browser SpeechRecognition already produced a clean transcript, use it immediately;
      // otherwise upload in-memory audio to /api/v1/voice/transcribe (Gemini Audio STT)
      if (liveText) {
        setStage('idle');
        setInterimTranscript('');
        onTranscriptReadyRef.current(liveText, {
          provider: 'Browser Speech Recognition (Local)',
          isExternal: false,
        });
        return;
      }

      if (!aiConfigured || recordedBlob.size < 250) {
        setStage('idle');
        setInterimTranscript('');
        setMicError('No clear speech captured. Speak closer to the microphone and retry.');
        return;
      }

      setStage('transcribing');
      try {
        const res = await novaApi.transcribeAudio(recordedBlob, preferences.voice_language);
        setStage('idle');
        setInterimTranscript('');
        if (res.text.trim()) {
          setActiveSttProvider(`${res.provider} (Zero Retention)`);
          onTranscriptReadyRef.current(res.text.trim(), {
            provider: res.provider,
            isExternal: res.processing_location === 'external',
          });
        } else {
          setMicError('No intelligible speech detected in recording.');
        }
      } catch (err) {
        setStage('idle');
        setInterimTranscript('');
        setMicError(err instanceof Error ? err.message : 'Transcription failed.');
      }
    };

    mediaRecorderRef.current = recorder;
    recorder.start(250);
  }, [
    aiConfigured,
    cleanupCaptureResources,
    preferences.voice_cloud_processing_enabled,
    preferences.voice_enabled,
    preferences.voice_language,
    preferences.voice_silence_timeout_ms,
    stopListening,
    stopSpeaking,
    stopWakeWord,
  ]);

  const speakWithBrowserFallback = useCallback(
    (text: string): Promise<void> =>
      new Promise((resolve) => {
        if (!browserTtsSupported || preferences.voice_muted || !preferences.voice_enabled) {
          resolve();
          return;
        }
        window.speechSynthesis.cancel();
        const cleanText = cleanMarkdownForSpeech(text);
        if (!cleanText) {
          resolve();
          return;
        }
        const utterance = new SpeechSynthesisUtterance(cleanText);
        utterance.lang = preferences.voice_language || 'en-US';
        utterance.rate = preferences.voice_speed || 1.0;
        utterance.volume = preferences.voice_volume ?? 0.9;
        utterance.onstart = () => {
          setStage('speaking');
          setActiveTtsProvider('Browser Speech Synthesis (Local)');
        };
        utterance.onend = () => {
          setStage('idle');
          setActiveTtsProvider(null);
          resolve();
        };
        utterance.onerror = () => {
          setStage('idle');
          setActiveTtsProvider(null);
          resolve();
        };
        window.speechSynthesis.speak(utterance);
      }),
    [
      browserTtsSupported,
      preferences.voice_enabled,
      preferences.voice_language,
      preferences.voice_muted,
      preferences.voice_speed,
      preferences.voice_volume,
    ],
  );

  const speak = useCallback(
    async (text: string): Promise<void> => {
      const trimmed = text.trim();
      if (!trimmed || !preferences.voice_enabled || preferences.voice_muted) return;
      stopSpeaking();

      if (!preferences.voice_cloud_processing_enabled) {
        await speakWithBrowserFallback(trimmed);
        return;
      }

      const controller = new AbortController();
      speakAbortRef.current = controller;
      setStage('speaking');
      setActiveTtsProvider('Edge Neural TTS (External)');

      try {
        const { blob, voiceId } = await novaApi.speakText(
          {
            text: trimmed,
            voice_id: preferences.voice_id,
            language: preferences.voice_language,
            rate: preferences.voice_speed,
          },
          controller.signal,
        );
        if (controller.signal.aborted) return;

        const objectUrl = URL.createObjectURL(blob);
        audioUrlRef.current = objectUrl;
        const audio = new Audio(objectUrl);
        audio.volume = preferences.voice_muted ? 0 : (preferences.voice_volume ?? 0.9);
        audioElemRef.current = audio;
        setActiveTtsProvider(`Edge Neural TTS · ${voiceId}`);

        await new Promise<void>((resolve) => {
          audio.onended = () => {
            stopSpeaking();
            resolve();
          };
          audio.onerror = () => {
            stopSpeaking();
            resolve();
          };
          audio.play().catch(() => {
            stopSpeaking();
            void speakWithBrowserFallback(trimmed).then(resolve);
          });
        });
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        // Automatic graceful fallback to browser speechSynthesis
        await speakWithBrowserFallback(trimmed);
      }
    },
    [
      preferences.voice_cloud_processing_enabled,
      preferences.voice_enabled,
      preferences.voice_id,
      preferences.voice_language,
      preferences.voice_muted,
      preferences.voice_speed,
      preferences.voice_volume,
      speakWithBrowserFallback,
      stopSpeaking,
    ],
  );

  // Sync live volume/mute onto active HTMLAudioElement
  useEffect(() => {
    if (audioElemRef.current) {
      audioElemRef.current.volume = preferences.voice_muted ? 0 : (preferences.voice_volume ?? 0.9);
    }
    if (preferences.voice_muted || !preferences.voice_enabled) {
      stopSpeaking();
    }
  }, [preferences.voice_muted, preferences.voice_volume, preferences.voice_enabled, stopSpeaking]);

  // Consent-gated local wake-word listener ("Hey NOVA")
  useEffect(() => {
    if (
      !preferences.voice_enabled ||
      !preferences.voice_wake_word_enabled ||
      stage !== 'idle' ||
      micActive
    ) {
      stopWakeWord();
      return;
    }

    const SpeechCtor = getSpeechRecognitionCtor();
    if (!SpeechCtor) {
      setWakeWordListening(false);
      return;
    }

    let cancelled = false;
    const startWakeListener = () => {
      if (cancelled) return;
      try {
        const sr = new SpeechCtor();
        sr.lang = preferences.voice_language || 'en-US';
        sr.continuous = true;
        sr.interimResults = true;
        sr.onresult = (event) => {
          for (let i = event.resultIndex; i < event.results.length; i += 1) {
            const phrase = (event.results[i][0]?.transcript || '').toLowerCase().trim();
            const match = phrase.match(/\b(?:hey\s+nova|ok\s+nova)\b(.*)$/i);
            if (match) {
              const trailingCommand = (match[1] || '').replace(/^[,.\s]+/, '').trim();
              stopWakeWord();
              if (event.results[i].isFinal && trailingCommand.length > 2) {
                onTranscriptReadyRef.current(trailingCommand, {
                  provider: 'Local Wake Word + Browser STT',
                  isExternal: false,
                });
              } else {
                void startListening();
              }
              return;
            }
          }
        };
        sr.onerror = (ev) => {
          if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
            setMicError('Wake word disabled: microphone permission denied.');
            stopWakeWord();
            onDisableWakeWord?.();
          }
        };
        sr.onend = () => {
          if (!cancelled && stageRef.current === 'idle') {
            window.setTimeout(startWakeListener, 400);
          }
        };
        sr.start();
        wakeRecognitionRef.current = sr;
        setWakeWordListening(true);
      } catch {
        setWakeWordListening(false);
      }
    };

    startWakeListener();
    return () => {
      cancelled = true;
      stopWakeWord();
    };
  }, [
    micActive,
    onDisableWakeWord,
    preferences.voice_enabled,
    preferences.voice_language,
    preferences.voice_wake_word_enabled,
    stage,
    startListening,
    stopWakeWord,
  ]);

  // Global keyboard shortcut: Alt+V toggles Push-to-Talk
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.key.toLowerCase() === 'v' && preferences.voice_enabled) {
        e.preventDefault();
        if (stageRef.current === 'listening') {
          stopListening();
        } else {
          void startListening();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [preferences.voice_enabled, startListening, stopListening]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopSpeaking();
      stopWakeWord();
      cleanupCaptureResources();
    };
  }, [cleanupCaptureResources, stopSpeaking, stopWakeWord]);

  return {
    stage,
    interimTranscript,
    audioLevels,
    micActive,
    wakeWordListening,
    micError,
    clearMicError: () => setMicError(null),
    activeTtsProvider,
    activeSttProvider,
    browserSttSupported,
    browserTtsSupported,
    startListening,
    stopListening,
    speak,
    stopSpeaking,
    killMicrophone,
  };
}
