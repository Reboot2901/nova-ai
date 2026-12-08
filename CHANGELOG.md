# Changelog

All notable changes to **NOVA AI** are documented in this file.

## [2.0.0] — 2026-12-08

### Added — NOVA AI V2.0 Complete Autonomous Personal Intelligence System
- **13-State NOVA Core & Optional Light Theme**: Expanded `NovaCore` with `retrying`, `fallback_active`, `synchronising`, `connected_remotely`, and `emergency_stopped` states; added Dark/Light theme switcher and `Local Intelligence (Ollama)` routing mode in Settings.
- **Voice Command Dispatcher & V2.0 Core Endpoints**: Added `POST /api/v1/voice/command`, `GET /api/v1/providers`, `POST /api/v1/diagnostics/ai`, and `GET /api/v1/security/events`.
- **NOVA Automation Studio**: Added Natural-Language Automation Creator (`POST /api/v1/workflows/from-nl`), zero-side-effect Dry-Run Preview (`POST /api/v1/workflows/test`), Pause/Cancel endpoints (`POST /api/v1/workflows/{id}/pause`, `/cancel`, `GET /api/v1/workflow-runs`), and HMAC-SHA256 + timestamp + single-use nonce replay-protected Webhooks (`POST /api/v1/workflows/{id}/webhook`).
- **NOVA Mobility, Device Pairing & Cross-Device Sync**: Added `MobilitySyncService` & `mobility_routes.py` (`GET/POST /api/v1/devices/*`, `GET/POST /api/v1/sync/*`, `GET/POST/DELETE /api/v1/notifications/*`) with short-lived single-use pairing codes (zero permanent credentials in QR), instant device revocation (`403 DEVICE_REVOKED`), conflict-aware idempotent sync that blocks sensitive offline replay, lock-screen privacy-safe notifications, **Connected Devices** & **Mobile Access** pages, mobile-friendly 7-tab bottom navigation bar, `scripts/start-nova.ps1`, and `docs/MOBILE_AND_PAIRING.md`.

## [1.0.1] — 2026-12-07

### Added & Fixed — AI Reliability & Intelligence Upgrade
- **Dynamic Model Discovery** (`GET /api/v1/models?refresh=true`): Discovers authorised `generateContent` chat models directly from Google's official API, filters out non-chat/retired identifiers, and annotates live per-model health (`operational`, `degraded`, `rate_limited`, `unavailable`).
- **Intelligent Model Router & Bounded Retries** (`backend/app/services/model_router.py`, `backend/app/services/gemini_service.py`): Supports `auto`, `fast`, `balanced`, `advanced`, and `manual` routing modes, configurable authorised fallback models, SDK retry deduplication (`HttpRetryOptions(attempts=1)`), jittered exponential backoff respecting provider retry hints, cancellation, and partial-stream safety (`AI_STREAM_INTERRUPTED`).
- **Accurate 12-State AI Connection Status**: Replaced misleading `AI Connected` indicator with genuine operational states (`AI Configured`, `AI Operational`, `Processing`, `Retrying`, `Fallback Active`, `Service Degraded`, `Rate Limited`, `Authentication Failed`, `Provider Unavailable`, `Backend Offline`, `Unconfigured`).
- **Modular Provider Registry & AI Diagnostics Dashboard** (`GET /api/v1/ai/diagnostics`, `POST /api/v1/ai/test-connection`, Settings page): Displays real latency, last verified model, retries, fallbacks, token usage, provider availability, and a functional **Test AI Connection** action.
- **Chat Reliability UX**: Live retry/fallback notices, **Retry Response** button with duplicate-user-message prevention (`reuse_last_user_message`), React StrictMode duplicate-send fix, and actual model badge beneath every response.

## [1.0.0] — 2026-12-07

### Added — Phase 8: NOVA Vision, Local AI (Ollama), Real Analytics, PWA & v1.0.0 Release
- **NOVA Vision** (`POST /api/v1/vision/analyze`, `VisionPage.tsx`): Consent-gated image/screenshot upload & optional webcam snapshot with visible active-camera indicator, OCR & UI troubleshooting modes, and zero disk retention. Activated `nova_vision` (**12/12 agents active**).
- **Local AI Mode (Ollama)** (`backend/app/services/ollama_service.py`, `GET /api/v1/local-ai/status`, `POST /api/v1/local-ai/chat`, Settings panel): Honest live availability probing and on-device prompt execution.
- **Genuine Recorded Analytics** (`GET /api/v1/analytics/summary`, `AnalyticsPage.tsx`): Real SQLite-backed productivity, measured tokens vs clearly labelled estimated cost, multi-agent success rate, governance counts, and security audit charts.
- **PWA Service Worker** (`frontend/public/sw.js`) for static shell caching while excluding live `/api/` requests.
- Complete v1.0.0 architecture, deployment, and agent-permissions documentation (`docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md`, `docs/AGENT_PERMISSIONS.md`).

## [1.0.0-phase7] — 2026-12-07

### Added — Phase 7: NOVA Auto, Approval Centre & Global Emergency Stop
- Persistent workflow engine and background scheduler (`backend/app/services/auto_engine.py`, `backend/app/api/auto_routes.py`) supporting `manual`, `interval`, `daily_time`, and `event` triggers, duplicate-execution guards, timezone-aware quiet hours, and proactive templates.
- Human-in-the-loop **Approval Centre** enforcing SHA-256 exact-argument binding, single-use replay blocking, expiry checks, and zero agent self-approval.
- Persisted **Global Emergency Stop** (`423 EMERGENCY_STOP_ACTIVE`) cancelling active runs, pausing workflows, blocking new agent/workflow/app executions, and requiring manual resumption.
- Frontend **Automations** (`AutomationsPage.tsx`), **Approval Centre** (`ApprovalCentrePage.tsx`), persistent top-bar **Emergency Stop** button, and live `NovaCore` `awaiting_approval`/`error` state integration.

## [1.0.0-phase6] — 2026-12-07

### Added — Phase 6: Multi-Agent Intelligence
- Compiled LangGraph `StateGraph` Multi-Agent Orchestrator (`backend/app/agents/orchestrator.py`) with bounded execution, least-privilege permission checks, and audited `agent_runs` persistence.
- **NOVA Docs Secure RAG** (`backend/app/services/docs_rag.py`) supporting PDF, DOCX, XLSX, CSV, TXT, and Markdown with page/section citations, prompt-injection detection, and confidentiality consent gating.
- **NOVA Guard** defensive SOC log analyzer with MITRE ATT&CK mapping and preliminary ISO 27001 / SOC 2 / CREST GRC control gap mapper.
- **NOVA Scholar** certification tracks & spaced-repetition flashcards, **NOVA Life** habit & streak tracker, **NOVA Research** honest evidence-separation engine, and interactive frontend pages (`DocumentsPage`, `CybersecurityPage`, `IntelligenceModulesPage`, and live LangGraph runner in `AgentsPage`).

## [1.0.0-phase5] — 2026-12-07

### Added — Phase 5: NOVA Personal & Office
- Persistent task manager (natural-language parser, subtasks, priorities, overdue tracking, recurrence), timezone-aware reminders, daily reflections, and approval-gated calendar/email proposals (`backend/app/services/personal_store.py`).
- Honest least-privilege Google Workspace OAuth integration layer with `<untrusted_email>` prompt-injection isolation (`backend/app/integrations/google_workspace.py`).
- Frontend **My Day**, **Tasks & Reminders**, and **Calendar / Email** workspaces (`MyDayPage`, `TasksPage`, `OfficePage`).

## [1.0.0-phase4] — 2026-12-07

### Added — Phase 4: NOVA System
- Standalone loopback-only Windows Desktop Companion (`desktop-companion/`) with shared-token auth, real `psutil` hardware telemetry, allowlisted application launching, sandboxed file search/duplicate detection, and diagnostics.
- Backend proxy endpoints (`backend/app/api/system_routes.py`) and live **System Monitor** (`SystemMonitorPage.tsx`) with Recharts CPU/RAM charts and instant disconnect toggle.

## [1.0.0-phase3] — 2026-12-07

### Added — Phase 3: Firebase & NOVA Memory
- Server-side Firebase Admin ID token verification (`backend/app/security/auth.py`), authorised account allowlist (`NOVA_ALLOWED_USER_EMAILS`), and owner-scoped storage isolation across all private records.
- Frontend Firebase Web SDK integration (`frontend/src/services/firebase.ts`) and glassmorphic **AuthGate** (Email/Password, Google Sign-In, Password Reset, persistent sessions, Logout, automatic Bearer token injection).
- Restrictive user-ownership `firebase/firestore.rules`, `firebase/storage.rules`, composite `firestore.indexes.json`, and `firebase/firebase.json` Emulator Suite config.
- Three-tier **NOVA Memory** engine (`backend/app/services/memory_service.py`) powered by `gemini-embedding-001` dense vectors (with deterministic offline semantic fallback), secret/password exclusion guard, prompt-injection poisoning guard, retention expiry, and simultaneous hard-delete across store and vector index.
- Full **NOVA Memory Dashboard** (`MemoryPage.tsx`), **Temporary Conversation Mode**, **Recalled Memories** transparency bar, and user-approved `"Save to NOVA Memory"` prompt in AI Chat.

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
