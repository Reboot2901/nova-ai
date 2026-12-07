"""NOVA Voice service (Phase 2): Neural Edge TTS & in-memory Gemini audio transcription.

Privacy guarantees:
- Raw audio bytes are processed strictly in memory and never written to disk.
- External cloud STT/TTS is blocked when the user disables `voice_cloud_processing_enabled`.
- Voice IDs and MIME types are validated against explicit allowlists.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time

import edge_tts
from google.genai import types

from app.models.schemas import (
    TranscribeResponse,
    UserPreferences,
    VoiceConfigResponse,
    VoiceLanguageOption,
    VoiceOption,
)
from app.services.gemini_service import GeminiService, NovaAIError

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_AUDIO_MIMES: set[str] = {
    "audio/webm",
    "audio/webm;codecs=opus",
    "audio/ogg",
    "audio/ogg;codecs=opus",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
}

SUPPORTED_LANGUAGES: tuple[VoiceLanguageOption, ...] = (
    VoiceLanguageOption(code="en-US", label="English (US)", native_label="English"),
    VoiceLanguageOption(code="en-IN", label="English (India)", native_label="English (IN)"),
    VoiceLanguageOption(code="en-GB", label="English (UK)", native_label="English (UK)"),
    VoiceLanguageOption(code="ta-IN", label="Tamil", native_label="தமிழ்"),
    VoiceLanguageOption(code="ml-IN", label="Malayalam", native_label="മലയാളം"),
    VoiceLanguageOption(code="te-IN", label="Telugu", native_label="తెలుగు"),
    VoiceLanguageOption(code="hi-IN", label="Hindi", native_label="हिन्दी"),
)

SUPPORTED_VOICES: tuple[VoiceOption, ...] = (
    VoiceOption(
        id="en-US-AriaNeural",
        label="Aria (Calm & Clear)",
        language="en-US",
        gender="female",
        provider="edge-tts",
        style="Assistant",
    ),
    VoiceOption(
        id="en-US-GuyNeural",
        label="Guy (Composed & Direct)",
        language="en-US",
        gender="male",
        provider="edge-tts",
        style="Professional",
    ),
    VoiceOption(
        id="en-US-JennyNeural",
        label="Jenny (Warm & Natural)",
        language="en-US",
        gender="female",
        provider="edge-tts",
        style="Conversational",
    ),
    VoiceOption(
        id="en-IN-NeerjaNeural",
        label="Neerja (Indian English)",
        language="en-IN",
        gender="female",
        provider="edge-tts",
        style="Clear",
    ),
    VoiceOption(
        id="en-IN-PrabhatNeural",
        label="Prabhat (Indian English)",
        language="en-IN",
        gender="male",
        provider="edge-tts",
        style="Professional",
    ),
    VoiceOption(
        id="en-GB-SoniaNeural",
        label="Sonia (British English)",
        language="en-GB",
        gender="female",
        provider="edge-tts",
        style="Refined",
    ),
    VoiceOption(
        id="en-GB-RyanNeural",
        label="Ryan (British English)",
        language="en-GB",
        gender="male",
        provider="edge-tts",
        style="Calm",
    ),
    VoiceOption(
        id="ta-IN-PallaviNeural",
        label="Pallavi (Tamil)",
        language="ta-IN",
        gender="female",
        provider="edge-tts",
        style="Natural",
    ),
    VoiceOption(
        id="ta-IN-ValluvarNeural",
        label="Valluvar (Tamil)",
        language="ta-IN",
        gender="male",
        provider="edge-tts",
        style="Clear",
    ),
    VoiceOption(
        id="ml-IN-SobhanaNeural",
        label="Sobhana (Malayalam)",
        language="ml-IN",
        gender="female",
        provider="edge-tts",
        style="Natural",
    ),
    VoiceOption(
        id="ml-IN-MidhunNeural",
        label="Midhun (Malayalam)",
        language="ml-IN",
        gender="male",
        provider="edge-tts",
        style="Clear",
    ),
    VoiceOption(
        id="te-IN-ShrutiNeural",
        label="Shruti (Telugu)",
        language="te-IN",
        gender="female",
        provider="edge-tts",
        style="Natural",
    ),
    VoiceOption(
        id="te-IN-MohanNeural",
        label="Mohan (Telugu)",
        language="te-IN",
        gender="male",
        provider="edge-tts",
        style="Clear",
    ),
    VoiceOption(
        id="hi-IN-SwaraNeural",
        label="Swara (Hindi)",
        language="hi-IN",
        gender="female",
        provider="edge-tts",
        style="Natural",
    ),
    VoiceOption(
        id="hi-IN-MadhurNeural",
        label="Madhur (Hindi)",
        language="hi-IN",
        gender="male",
        provider="edge-tts",
        style="Clear",
    ),
)

ALLOWED_VOICE_IDS: set[str] = {v.id for v in SUPPORTED_VOICES}
ALLOWED_LANGUAGE_CODES: set[str] = {lang.code for lang in SUPPORTED_LANGUAGES}


def clean_text_for_speech(raw: str) -> str:
    """Strip Markdown syntax and code fences so spoken replies sound natural."""
    text = re.sub(r"```[\s\S]*?```", " Code block omitted for voice playback. ", raw)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
    text = re.sub(r"[#*_~>|]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:3000]


def format_edge_rate(speed: float) -> str:
    """Convert numeric playback speed (0.6..1.8) into Edge TTS rate string."""
    clamped = max(0.6, min(1.8, speed))
    pct = round((clamped - 1.0) * 100)
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def resolve_voice_for_language(voice_id: str | None, language: str | None) -> str:
    """Return an allowlisted Edge neural voice ID matching requested voice or language."""
    if voice_id and voice_id in ALLOWED_VOICE_IDS:
        return voice_id
    if language:
        for v in SUPPORTED_VOICES:
            if v.language == language:
                return v.id
    return "en-US-AriaNeural"


class VoiceService:
    """Coordinates Edge TTS neural synthesis and in-memory audio transcription."""

    def get_config(self, *, ai_configured: bool, prefs: UserPreferences) -> VoiceConfigResponse:
        stt_providers = ["browser-speech-recognition"]
        if ai_configured and prefs.voice_cloud_processing_enabled:
            stt_providers.insert(0, "gemini-audio-stt")

        tts_providers = ["browser-speech-synthesis"]
        if prefs.voice_cloud_processing_enabled:
            tts_providers.insert(0, "edge-tts")

        return VoiceConfigResponse(
            voice_enabled=prefs.voice_enabled,
            cloud_speech_enabled=prefs.voice_cloud_processing_enabled,
            edge_tts_available=True,
            cloud_stt_available=ai_configured,
            stt_providers=stt_providers,
            tts_providers=tts_providers,
            languages=list(SUPPORTED_LANGUAGES),
            voices=list(SUPPORTED_VOICES),
            privacy_notice=(
                "Raw audio is never saved to disk. Disable 'Cloud Speech Processing' in Voice "
                "settings to keep all speech recognition and synthesis inside your browser."
            ),
        )

    async def synthesize_speech(
        self,
        *,
        text: str,
        prefs: UserPreferences,
        voice_id: str | None = None,
        language: str | None = None,
        rate: float | None = None,
    ) -> tuple[bytes, str]:
        """Generate MP3 speech audio in memory using Edge TTS."""
        if not prefs.voice_enabled:
            raise NovaAIError(
                code="VOICE_DISABLED",
                status_code=403,
                message="Voice output is currently disabled in NOVA Settings.",
            )
        if not prefs.voice_cloud_processing_enabled:
            raise NovaAIError(
                code="CLOUD_VOICE_DISABLED",
                status_code=403,
                message=(
                    "Cloud speech synthesis (Edge TTS) is disabled by your privacy settings. "
                    "Using browser speech synthesis instead."
                ),
            )

        spoken = clean_text_for_speech(text)
        if not spoken:
            raise NovaAIError(
                code="EMPTY_SPEECH_TEXT",
                status_code=400,
                message="No speakable text provided.",
            )

        selected_voice = resolve_voice_for_language(
            voice_id or prefs.voice_id,
            language or prefs.voice_language,
        )
        edge_rate = format_edge_rate(rate if rate is not None else prefs.voice_speed)

        try:
            communicate = edge_tts.Communicate(spoken, voice=selected_voice, rate=edge_rate)
            audio_chunks: list[bytes] = []
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    audio_chunks.append(chunk["data"])
            audio_bytes = b"".join(audio_chunks)
        except Exception as exc:
            logger.warning("Edge TTS synthesis failed: %s", type(exc).__name__)
            raise NovaAIError(
                code="TTS_PROVIDER_UNAVAILABLE",
                status_code=502,
                message=(
                    "Edge TTS service is temporarily unreachable. "
                    "Falling back to browser speech synthesis."
                ),
            ) from exc

        if not audio_bytes:
            raise NovaAIError(
                code="TTS_EMPTY_AUDIO",
                status_code=502,
                message="TTS provider returned empty audio.",
            )
        return audio_bytes, selected_voice

    async def transcribe_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        language: str | None,
        prefs: UserPreferences,
        gemini: GeminiService,
    ) -> TranscribeResponse:
        """Transcribe uploaded audio purely in memory using Gemini multimodal audio."""
        if not prefs.voice_enabled:
            raise NovaAIError(
                code="VOICE_DISABLED",
                status_code=403,
                message="Voice input is currently disabled in NOVA Settings.",
            )
        if not prefs.voice_cloud_processing_enabled:
            raise NovaAIError(
                code="CLOUD_VOICE_DISABLED",
                status_code=403,
                message=(
                    "Cloud speech-to-text is disabled in your privacy settings. "
                    "Use browser speech recognition or re-enable cloud speech processing."
                ),
            )

        normalized_mime = (mime_type or "audio/webm").split(";")[0].strip().lower()
        if normalized_mime not in {m.split(";")[0] for m in ALLOWED_AUDIO_MIMES}:
            raise NovaAIError(
                code="UNSUPPORTED_AUDIO_TYPE",
                status_code=400,
                message=f"Audio MIME type '{normalized_mime}' is not supported.",
            )
        if not audio_bytes:
            raise NovaAIError(
                code="EMPTY_AUDIO",
                status_code=400,
                message="Audio recording was empty. Please speak clearly and try again.",
            )
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise NovaAIError(
                code="AUDIO_TOO_LARGE",
                status_code=413,
                message="Audio clip exceeds the 10 MB limit.",
            )

        target_lang = (
            language
            if language in ALLOWED_LANGUAGE_CODES
            else prefs.voice_language or "en-US"
        )
        client = gemini._get_client()
        stt_model = "gemini-3.5-flash-lite"
        prompt = (
            f"Transcribe this spoken audio accurately in {target_lang}. "
            "Return ONLY the exact verbatim spoken transcript with proper punctuation. "
            "If there is no intelligible speech, return an empty string."
        )

        start = time.perf_counter()
        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=stt_model,
                    contents=[
                        prompt,
                        types.Part.from_bytes(data=audio_bytes, mime_type=normalized_mime),
                    ],
                    config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=1024),
                ),
                timeout=gemini.settings.nova_request_timeout_seconds,
            )
        except Exception as exc:
            raise gemini._classify_provider_error(exc) from exc

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        transcript = (response.text or "").strip()
        return TranscribeResponse(
            text=transcript,
            language=target_lang,
            provider=f"gemini-audio ({stt_model})",
            processing_location="external",
            duration_ms=elapsed_ms,
            raw_audio_retained=False,
        )
