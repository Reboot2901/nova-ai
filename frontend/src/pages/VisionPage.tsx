import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import { Camera, CameraOff, Eye, ShieldCheck, Trash2, Upload } from 'lucide-react';
import { novaApi } from '../services/api';
import { MarkdownContent } from '../components/chat/MarkdownContent';

export function VisionPage({ onActivityChanged }: { onActivityChanged: () => void }) {
  const [file, setFile] = useState<File | Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [prompt, setPrompt] = useState('Describe key details and transcribe any visible text.');
  const [mode, setMode] = useState<'general' | 'ocr' | 'ui_troubleshoot'>('general');
  const [consent, setConsent] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{
    analysis: string;
    model: string;
    mode: string;
    filename: string;
    image_retained_on_disk: boolean;
    latency_ms: number;
  } | null>(null);

  const [cameraActive, setCameraActive] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  useEffect(() => {
    return () => {
      stopCamera();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const setImageBlob = (blob: File | Blob) => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(blob);
    setPreviewUrl(URL.createObjectURL(blob));
    setResult(null);
    setError(null);
  };

  const handleClearImage = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(null);
    setPreviewUrl(null);
    setResult(null);
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0];
    e.target.value = '';
    if (!selected) return;
    setImageBlob(selected);
  };

  const handleStartCamera = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      streamRef.current = stream;
      setCameraActive(true);
      window.setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          void videoRef.current.play();
        }
      }, 60);
    } catch {
      setError('Camera access was denied or no camera device is available.');
    }
  };

  const handleCaptureFrame = () => {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (blob) {
        setImageBlob(blob);
        stopCamera();
      }
    }, 'image/png');
  };

  const handleAnalyze = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setAnalyzing(true);
    setError(null);
    try {
      const res = await novaApi.analyzeVisionImage(file, prompt.trim(), mode, consent);
      setResult(res);
      onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'NOVA Vision analysis failed.');
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <Eye className="w-6 h-6 text-[#00D9FF]" />
          NOVA Vision — Consent-Gated Visual Intelligence
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Analyse user-selected screenshots, PNG/JPEG/WebP images, or an explicit single webcam
          frame for OCR and UI troubleshooting. Images are processed in memory with zero disk
          retention.
        </p>
      </div>

      {cameraActive && (
        <div className="rounded-xl bg-[#EF4444]/15 border border-[#EF4444]/50 p-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#FCA5A5]">
          <span className="flex items-center gap-2 font-semibold">
            <span className="w-2.5 h-2.5 rounded-full bg-[#EF4444] animate-pulse" />
            Camera Active — Explicit User Session
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={handleCaptureFrame}
              className="px-3 py-1 rounded-lg bg-[#00D9FF] text-[#070B14] font-semibold cursor-pointer"
            >
              Capture Single Frame
            </button>
            <button
              type="button"
              onClick={stopCamera}
              className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-[#EF4444] text-white font-semibold cursor-pointer"
            >
              <CameraOff className="w-3.5 h-3.5" />
              Turn Camera Off
            </button>
          </div>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3 text-xs text-[#FCA5A5]"
        >
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form onSubmit={handleAnalyze} className="lg:col-span-6 nova-glass rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] font-semibold text-xs cursor-pointer">
              <Upload className="w-4 h-4" />
              Upload Screenshot / Image
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={handleFileChange}
                className="hidden"
              />
            </label>
            {!cameraActive && (
              <button
                type="button"
                onClick={() => void handleStartCamera()}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-[#E6F1FF] text-xs font-medium cursor-pointer"
              >
                <Camera className="w-4 h-4 text-[#00D9FF]" />
                Optional Webcam Snapshot
              </button>
            )}
            {file && (
              <button
                type="button"
                onClick={handleClearImage}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#EF4444]/15 text-[#FCA5A5] text-xs cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Delete Image
              </button>
            )}
          </div>

          {cameraActive && (
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full rounded-xl border border-slate-700 bg-black max-h-64 object-contain"
            />
          )}

          {previewUrl && !cameraActive && (
            <img
              src={previewUrl}
              alt="Selected visual input"
              className="w-full max-h-64 object-contain rounded-xl border border-slate-800 bg-[#070B14]"
            />
          )}

          <div className="grid grid-cols-3 gap-2">
            {(
              [
                ['general', 'General Vision'],
                ['ocr', 'OCR Text Extract'],
                ['ui_troubleshoot', 'UI Troubleshoot'],
              ] as const
            ).map(([m, label]) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={`py-2 px-2 rounded-xl text-xs font-medium border cursor-pointer ${
                  mode === m
                    ? 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/45'
                    : 'bg-[#070B14]/70 text-[#94A3B8] border-slate-800'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <textarea
            rows={3}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="What would you like NOVA Vision to inspect?"
            className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-3 text-xs text-[#E6F1FF]"
          />

          <label className="flex items-start gap-2.5 text-xs text-[#94A3B8] cursor-pointer">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="accent-[#00D9FF] mt-0.5"
            />
            <span>
              I explicitly consent to sending this selected image to NOVA Vision (Gemini). No image
              file is retained on disk after analysis.
            </span>
          </label>

          <button
            type="submit"
            disabled={!file || !consent || analyzing}
            className="w-full py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] disabled:opacity-45 text-[#070B14] font-semibold text-xs cursor-pointer"
          >
            {analyzing ? 'Analysing Visual Input...' : 'Analyse with NOVA Vision'}
          </button>
        </form>

        <section className="lg:col-span-6 nova-glass rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#E6F1FF]">Visual Analysis Result</h2>
            <span className="inline-flex items-center gap-1 text-[10px] font-mono text-[#4ADE80]">
              <ShieldCheck className="w-3.5 h-3.5" />
              Zero Disk Retention
            </span>
          </div>

          {!result ? (
            <p className="text-xs text-[#94A3B8] py-12 text-center">
              Upload a screenshot or image, confirm consent, and run analysis to see structured
              output here.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="text-[11px] font-mono text-[#67E8F9] flex flex-wrap gap-3">
                <span>Model: {result.model}</span>
                <span>Mode: {result.mode}</span>
                <span>{result.latency_ms} ms</span>
                <span>Retained on disk: {String(result.image_retained_on_disk)}</span>
              </div>
              <div className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-4">
                <MarkdownContent content={result.analysis} />
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
