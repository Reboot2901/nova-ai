# Changelog

All notable changes to **NOVA AI** are documented in this file.

## [1.0.0-phase2] — 2026-12-07

### Added — Phase 2: NOVA Voice
- Backend `VoiceService` with neural `edge-tts` MP3 synthesis (`POST /api/v1/voice/speak`), in-memory Gemini multimodal audio transcription (`POST /api/v1/voice/transcribe`), voice configuration catalog (`GET /api/v1/voice/config`), and zero raw-audio disk retention.
- Multi-language voice profiles across English (US/IN/UK), Tamil (`ta-IN`), Malayalam (`ml-IN`), Telugu (`te-IN`), and Hindi (`hi-IN`).
- Individual transcript deletion endpoint (`DELETE /api/v1/conversations/{id}/messages/{message_id}`).
- Live Web Audio API `AnalyserNode` frequency bars wired directly into `NovaCore` plus RMS silence auto-stop detection.
- `VoiceAssistantPage` console featuring push-to-talk (`Alt+V`), live interim transcription, continuous conversation mode, voice interruption (barge-in), speaking speed/volume/mute controls, cloud-speech privacy toggle, and explicit consent-gated local `"Hey NOVA"` wake word.
- Persistent global top-bar **Microphone Active** indicator with immediate one-click **Mic Off** kill switch and integrated voice buttons in AI Chat, Command Centre, and Settings.

## [1.0.0-phase1] — 2026-12-07

### Added — Phase 1: NOVA Foundation
- Monorepo architecture (`frontend/`, `backend/`, `desktop-companion/`, `firebase/`, `docs/`, `scripts/`).
- FastAPI backend (`/api/v1`) with versioned REST endpoints, OpenAPI docs, Pydantic v2 validation, CORS restrictions, rate limiting, request size limits, security headers, and secret-redacting logging.
- Official `google-genai` Python SDK integration with streaming SSE chat (`POST /api/v1/chat/stream`), non-streaming chat (`POST /api/v1/chat`), response regeneration, and configurable current Gemini models (`gemini-3.8-flash` default).
- Local SQLite persistence for conversations, messages, user preferences, and real audit activity logs with a clean repository interface prepared for Phase 3 Cloud Firestore migration.
- React + TypeScript + Vite + Tailwind CSS + Framer Motion + Lucide + Recharts frontend with PWA manifest.
- Original NOVA visual identity and animated 4-point star **NOVA Intelligence Core** supporting all 9 real operational states (`standby`, `listening`, `thinking`, `speaking`, `executing`, `awaiting_approval`, `success`, `offline`, `error`).
- Futuristic skippable **Startup Sequence** backed by genuine `GET /api/v1/system/readiness` probes with reduced-motion support.
- Responsive **Command Centre** and collapsible 20-module sidebar navigation with honest status labelling for upcoming Phase 2–8 modules.
- Full **AI Chat** workspace featuring SSE streaming, stop generation, regenerate, markdown & code block rendering with copy, conversation search/create/rename/delete, model selection, response preferences, and Phase 1 safe text-file attachment preview.
- Automated backend (Pytest + Ruff) and frontend (Vitest + TypeScript + ESLint) test suites and Windows PowerShell startup scripts.
