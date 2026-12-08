# NOVA AI — Development Progress Tracker

**Project:** NOVA — Neural Optimised Virtual Assistant  
**Tagline:** Your world. Intelligently connected.  
**Current Active Phase:** Phase 8 — Complete (`v1.0.0` — All 8 Phases Completed & Verified)  
**Last Updated:** 2026-12-07  

---

## Phase Overview

- [x] **Phase 1 — NOVA Foundation** (100% — Completed & Verified)
- [x] **Phase 2 — NOVA Voice** (100% — Completed & Verified)
- [x] **Phase 3 — Firebase and NOVA Memory** (100% — Completed & Verified)
- [x] **Phase 4 — NOVA System** (100% — Completed & Verified)
- [x] **Phase 5 — NOVA Personal and Office** (100% — Completed & Verified)
- [x] **Phase 6 — Multi-Agent Intelligence** (100% — Completed & Verified)
- [x] **Phase 7 — NOVA Auto** (100% — Completed & Verified)
- [x] **Phase 8 — Advanced Features, Security and Deployment** (100% — Completed & Verified)

---

## Phase 1 — NOVA Foundation

### Objectives
Establish the core React + TypeScript frontend, FastAPI + Python backend, NOVA branding, animated NOVA Intelligence Core, real readiness-driven startup sequence, Command Centre, streaming Gemini AI chat interface, local SQLite persistence (with Phase 3 Firestore migration path), Phase 1 security controls, and automated tests.

### Planned & Implemented Features
- [x] Workspace inspection & toolchain verification (Python 3.14, uv 0.13.13, Git 2.53.0, Node.js v26.14.0 LTS)
- [x] Monorepo directory structure & local Git repository initialisation (`main`)
- [x] Root documentation (`README.md`, `SECURITY.md`, `CHANGELOG.md`, `DEVELOPMENT_PROGRESS.md`, `.env.example`, `.gitignore`, `docs/PHASE_1_PLAN.md`)
- [x] FastAPI versioned `/api/v1` backend (`health`, `system/readiness`, `models`, `agents`, `preferences`, `conversations`, `chat`, `chat/stream`, `regenerate`, `attachments/preview`, `activity`)
- [x] Official `google-genai` SDK integration supporting current Gemini models (`gemini-3.8-flash` default) with streaming SSE, non-streaming chat, and honest `Unconfigured` setup guidance when `GEMINI_API_KEY` is absent
- [x] Local SQLite repository layer (`conversations`, `messages`, `preferences`, `activity_logs`) designed for Phase 3 Firestore migration
- [x] Phase 1 security controls (explicit CORS, per-IP sliding-window rate limiting, payload size caps, HTTP security headers, secret-redacting log filter, attachment allowlist + `<untrusted_attachment>` delimiters, deny-by-default placeholder Firebase rules)
- [x] React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + Framer Motion + Lucide + Recharts + PWA manifest frontend
- [x] Original animated **NOVA Intelligence Core** supporting all 9 real operational states, configurable animation intensity, and reduced-motion support
- [x] Skippable futuristic **Startup Sequence** backed by genuine `GET /api/v1/system/readiness` probes
- [x] Responsive **Command Centre** & collapsible 20-module sidebar navigation with customizable widgets and honest Phase 2–8 module roadmap views
- [x] Full **AI Chat** workspace with SSE streaming, Stop Generating, Regenerate, Copy response & code blocks, conversation search/create/rename/delete, model picker, and Phase 1 safe text-file attachment previews
- [x] Automated backend & frontend tests, linters, production build, and live browser responsive verification (`320px`, `375px`, `768px`, `1024px`, `1440px`)

### Files Created
- Root: `.gitignore`, `.env.example`, `README.md`, `SECURITY.md`, `CHANGELOG.md`, `DEVELOPMENT_PROGRESS.md`
- Docs & CI & Scripts: `docs/PHASE_1_PLAN.md`, `docs/screenshots/command-centre-phase1.png`, `docs/screenshots/settings-phase1.png`, `.github/workflows/ci.yml`, `scripts/start-backend.ps1`, `scripts/start-frontend.ps1`, `scripts/start-dev.ps1`
- Firebase placeholders: `firebase/firestore.rules`, `firebase/storage.rules`, `firebase/firestore.indexes.json`
- Backend: `backend/pyproject.toml`, `backend/requirements.txt`, `backend/app/__init__.py`, `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/models/schemas.py`, `backend/app/agents/registry.py`, `backend/app/security/logging.py`, `backend/app/security/middleware.py`, `backend/app/services/storage.py`, `backend/app/services/attachments.py`, `backend/app/services/gemini_service.py`, `backend/app/api/routes.py`, `backend/tests/test_api.py`
- Frontend: `frontend/package.json`, `frontend/tsconfig.json`, `frontend/tsconfig.app.json`, `frontend/tsconfig.node.json`, `frontend/vite.config.ts`, `frontend/eslint.config.js`, `frontend/index.html`, `frontend/public/manifest.webmanifest`, `frontend/public/nova-icon.svg`, `frontend/src/vite-env.d.ts`, `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/styles/index.css`, `frontend/src/types/nova.ts`, `frontend/src/utils/navigation.ts`, `frontend/src/services/api.ts`, `frontend/src/components/common/ErrorBoundary.tsx`, `frontend/src/components/common/StatusBadge.tsx`, `frontend/src/components/common/AmbientParticles.tsx`, `frontend/src/components/core/NovaCore.tsx`, `frontend/src/components/core/StartupSequence.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/components/chat/MarkdownContent.tsx`, `frontend/src/pages/CommandCentrePage.tsx`, `frontend/src/pages/ChatPage.tsx`, `frontend/src/pages/AgentsPage.tsx`, `frontend/src/pages/ActivityLogsPage.tsx`, `frontend/src/pages/SecurityPage.tsx`, `frontend/src/pages/SettingsPage.tsx`, `frontend/src/pages/ModuleRoadmapPage.tsx`, `frontend/tests/setup.ts`, `frontend/tests/App.test.tsx`

### Files Modified (Post-QA Fixes)
- `frontend/src/components/core/NovaCore.tsx` — Fixed SVG `transformOrigin` / `transformBox: 'view-box'` so concentric orbital rings rotate centered on `(120, 120)` and added initial opacity to eliminate Framer Motion warning.
- `backend/app/core/config.py` — Restricted Gemini key resolution to explicit `GEMINI_API_KEY` so unrelated system `GOOGLE_API_KEY` values never produce a false `Configured` readiness status.

### Dependencies
- **Runtime / Tooling:** Python 3.14.0 (venv CPython 3.12.16 via `uv 0.13.13`), Git 2.53.0, Node.js v26.14.0 LTS (`npm 11.21.3`)
- **Backend:** `fastapi==0.165.2`, `uvicorn==0.55.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `google-genai==1.75.0`, `python-multipart==0.0.34`, `pytest==8.4.2`, `httpx==0.29.0`, `ruff==0.17.6`
- **Frontend:** `react@19`, `typescript@5.7`, `vite@6.4`, `tailwindcss@4`, `framer-motion@12`, `lucide-react`, `recharts`, `react-markdown`, `remark-gfm`, `vitest@3`, `@testing-library/react`, `eslint@9`

### Configuration Requirements
- `GEMINI_API_KEY` in `backend/.env` is required to execute live Gemini API responses. Until set, NOVA accurately reports `AI Provider (Gemini): Unconfigured` and displays setup instructions.

### Test Results
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (`tests/test_api.py`) | **Passed** | 10/10 passed (health, headers, readiness configured/unconfigured, models/agents, preferences, CRUD/search, streaming/non-streaming chat, regenerate, attachments, rate limiting, secret redaction) |
| Backend Ruff Lint (`ruff check app tests`) | **Passed** | 0 errors |
| Frontend Vitest (`tests/App.test.tsx`) | **Passed** | 4/4 passed (NovaCore states, StartupSequence real readiness, App navigation, offline backend degradation) |
| Frontend ESLint (`npm.cmd run lint`) | **Passed** | 0 errors, 0 warnings |
| Frontend TypeScript + Vite Build (`npm.cmd run build`) | **Passed** | `tsc -b && vite build` succeeded cleanly |
| Live Browser Responsive QA (`320, 375, 768, 1024, 1440px`) | **Passed** | Zero horizontal overflow, mobile drawer verified, Startup Sequence + Command Centre + AI Chat + Agents + Security + Activity + Settings verified with zero console errors |
| Live Gemini API Completion (Real Key) | **Passed** | Verified live SSE streaming end-to-end (`POST /api/v1/chat/stream`, 2.37s on `gemini-3.6-flash`; `gemini-3.5-flash-lite` 2.07s; `gemini-3.8-flash` verified with transient 503 overload handling) |

### Security Checks
- [x] Zero secrets hardcoded or exposed to frontend bundle
- [x] Restricted CORS allowlist active (`127.0.0.1:5173`, `localhost:5173`)
- [x] Sliding-window rate limiting (`429 Too Many Requests`) tested and passing
- [x] Request payload cap (`413`) and attachment extension allowlist (`400`) enforced
- [x] Prompt-injection delimiters (`<untrusted_attachment>`) verified in unit tests
- [x] Secret-redacting log filter tested against Google keys and Bearer tokens
- [x] Deny-by-default placeholder Firebase Firestore & Storage rules committed

### Known Issues / Remaining Items
- `gemini-3.8-flash` occasionally returns transient Google upstream `503 UNAVAILABLE` during demand spikes; NOVA now classifies this cleanly as `AI_PROVIDER_OVERLOADED`, retries once, and defaults local `.env` to `gemini-3.6-flash` for reliable 2–3s streaming.
- Vite production bundle emits a standard chunk-size info notice (`~1.03 MB` uncompressed / `302 KB` gzipped due to Recharts + Framer Motion); route-level lazy splitting can be added in Phase 2/8.
- Starlette emits a minor test-only deprecation warning about `httpx` vs `httpx2` inside `TestClient`.

### Completion Percentage
**100%** (Phase 1 Foundation complete)

---

## Phase 2 — NOVA Voice

### Objectives
Deliver natural two-way voice interaction with push-to-talk, live transcription, neural multi-language TTS + browser fallback, silence detection, live Web Audio waveform visualization in NOVA Core, audio interruption (barge-in), explicit voice privacy controls, and consent-gated optional local `"Hey NOVA"` wake-word support.

### Planned & Implemented Features
- [x] Backend voice service (`edge-tts` neural synthesis + in-memory Gemini multimodal audio STT with zero disk retention)
- [x] Versioned voice endpoints: `GET /api/v1/voice/config`, `POST /api/v1/voice/transcribe`, `POST /api/v1/voice/speak`, and `DELETE /api/v1/conversations/{id}/messages/{message_id}` for individual transcript deletion
- [x] Extensible multi-language support: English (US/IN/UK), Tamil (`ta-IN`), Malayalam (`ml-IN`), Telugu (`te-IN`), and Hindi (`hi-IN`) with 15 allowlisted neural voices
- [x] Live Web Audio API `AnalyserNode` waveform integration directly inside `NovaCore`
- [x] `useVoiceEngine` hook: push-to-talk (`Alt+V`), Web Audio RMS silence detection auto-stop, real-time browser interim transcription + backend STT, Edge TTS + browser `speechSynthesis` fallback, instant barge-in/interruption, and graceful microphone denial handling
- [x] Dedicated **NOVA Voice Console** (`VoiceAssistantPage`) with speaking speed, volume, mute, continuous conversation mode, cloud-speech privacy toggle, and explicit consent dialog for optional local `"Hey NOVA"` wake word
- [x] Persistent top-bar **Microphone Active** indicator + immediate one-click **Mic Off** kill switch and **Stop Audio** button
- [x] Integrated voice input + per-message **Speak** & **Delete** controls inside AI Chat, Command Centre push-to-talk, and Settings voice panel

### Files Created (Phase 2)
- `backend/app/services/voice_service.py`
- `backend/tests/test_voice.py`
- `frontend/src/hooks/useVoiceEngine.ts`
- `frontend/src/pages/VoiceAssistantPage.tsx`

### Files Modified (Phase 2)
- `backend/pyproject.toml`, `backend/requirements.txt` (`edge-tts>=7.0.0,<8.0.0`)
- `backend/app/core/config.py` (`1.0.0-phase2`, 10 MB request limit for audio)
- `backend/app/models/schemas.py` (voice preferences & voice API schemas)
- `backend/app/services/storage.py` (`delete_message` for transcript deletion)
- `backend/app/main.py`, `backend/app/api/routes.py` (voice endpoints & Voice Engine readiness check)
- `frontend/src/types/nova.ts`, `frontend/src/services/api.ts`, `frontend/src/utils/navigation.ts`
- `frontend/src/components/core/NovaCore.tsx` (real Web Audio `audioLevels` bars)
- `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/App.tsx`
- `frontend/src/pages/CommandCentrePage.tsx`, `frontend/src/pages/ChatPage.tsx`, `frontend/src/pages/SettingsPage.tsx`
- `frontend/tests/App.test.tsx`

### Dependencies Added
- **Backend:** `edge-tts==7.4.2` (plus `aiohttp==3.14.5`)

### Configuration Requirements
- No extra API key is needed for Edge TTS or browser Web Speech APIs.
- Cloud audio transcription (`POST /api/v1/voice/transcribe`) reuses the server-side `GEMINI_API_KEY` in `backend/.env` when `voice_cloud_processing_enabled` is enabled.

### Test Results (Phase 2)
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (`tests/test_api.py` + `tests/test_voice.py`) | **Passed** | 14/14 passed (all 10 Phase 1 + 4 Phase 2 voice, privacy 403 gates, MIME checks, transcript deletion) |
| Backend Ruff Lint | **Passed** | 0 errors |
| Live Edge TTS (`POST /api/v1/voice/speak`) | **Passed** | Returned `200 audio/mpeg`, 18,144 bytes, `X-Raw-Audio-Retained: false` |
| Frontend Vitest (`tests/App.test.tsx`) | **Passed** | 5/5 passed (NovaCore live audio levels, wake-word consent, mic denial error, audio interruption, multi-language selector, Phase 1 regression) |
| Frontend ESLint & TypeScript + Vite Build | **Passed** | 0 errors, 0 warnings |
| Physical Microphone Hardware Capture | **Not Tested** | Requires live user microphone hardware in browser tab; Web Audio / MediaRecorder / denial paths tested via mocks & live Edge TTS verified |

### Security & Privacy Checks (Phase 2)
- [x] Raw audio never written to disk (`X-Raw-Audio-Retained: false`)
- [x] Disabling `voice_cloud_processing_enabled` deterministically blocks `/api/v1/voice/speak` and `/api/v1/voice/transcribe` (`403 CLOUD_VOICE_DISABLED`)
- [x] Disabling `voice_enabled` blocks voice endpoints (`403 VOICE_DISABLED`) and removes mic controls from the UI
- [x] Wake word (`"Hey NOVA"`) defaults to `false` and requires explicit consent confirmation before activating
- [x] Persistent top-bar microphone indicator and one-click **Mic Off** kill switch wired globally
- [x] Voice IDs and audio MIME types validated against strict allowlists

### Known Issues
- Browser Web Speech API (`SpeechRecognition`) availability varies by browser engine (supported in Chromium/Edge; unsupported browsers automatically use MediaRecorder + backend STT when cloud speech is enabled).

### Completion Percentage
**100%** (Phase 2 NOVA Voice complete)

---

## Phase 3 — Firebase and NOVA Memory

### Objectives
Implement server-side Firebase Authentication with authorised allowlist enforcement, restrictive Firestore & Storage security rules and Emulator Suite config, owner-scoped persistence across all private records, and the three-tier **NOVA Memory** system (short-term + temporary conversations, user-approved long-term memory, and semantic embedding retrieval) with full security guards and dashboard controls.

### Planned & Implemented Features
- [x] Firebase Admin SDK (`firebase-admin==7.8.0`) server-side ID token verification (`backend/app/security/auth.py`), authorised email allowlist (`NOVA_ALLOWED_USER_EMAILS`), and transparent local-dev fallback when Firebase credentials are unconfigured
- [x] Firebase Web SDK (`firebase`) client integration (`frontend/src/services/firebase.ts`) + protected **AuthGate** (Email/Password, Google Sign-In, Password Reset, persistent sessions, automatic `Authorization: Bearer` header injection, Logout)
- [x] Restrictive user-ownership `firebase/firestore.rules` (covering all 19 NOVA collections), `firebase/storage.rules` (owner-scoped `/users/{uid}/**` with 10 MB cap & MIME allowlist), `firebase/firestore.indexes.json`, and `firebase/firebase.json` Emulator Suite config
- [x] Non-breaking owner-scoped SQLite storage migration (`owner_id` enforced on conversations, messages, preferences, memories, and activity logs)
- [x] **NOVA Memory Engine** (`backend/app/services/memory_service.py`): live `gemini-embedding-001` dense embeddings with offline local semantic vector fallback, top-K relevant memory recall injected into `<nova_memory>`, secret/password exclusion guard, prompt-injection/poisoning guard, automatic retention expiry, and simultaneous hard-delete across store + vectors
- [x] Memory APIs (`GET /api/v1/auth/status`, `GET/POST/PATCH/DELETE /api/v1/memory`, `GET /api/v1/memory/export`, `DELETE /api/v1/conversations`)
- [x] **NOVA Memory Dashboard** (`MemoryPage.tsx`): view, semantic search, category filter, add, inline edit, hard-delete, JSON export, disable memory, retention period selector, and confirmed clear-history controls
- [x] **Temporary Conversation Mode** toggle, **Recalled Memories** transparency bar, and explicit user-approved **"Save to NOVA Memory"** prompt in AI Chat

### Files Created (Phase 3)
- `backend/app/security/auth.py`
- `backend/app/services/memory_service.py`
- `backend/tests/test_phase3_memory_auth.py`
- `firebase/firebase.json`
- `frontend/src/services/firebase.ts`
- `frontend/src/components/auth/AuthGate.tsx`
- `frontend/src/pages/MemoryPage.tsx`

### Files Modified (Phase 3)
- Backend: `backend/pyproject.toml`, `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/models/schemas.py`, `backend/app/services/storage.py`, `backend/app/services/gemini_service.py`, `backend/app/api/routes.py`, `backend/app/main.py`, `backend/tests/test_api.py`
- Firebase Rules: `firebase/firestore.rules`, `firebase/storage.rules`, `firebase/firestore.indexes.json`
- Frontend: `frontend/package.json`, `frontend/src/types/nova.ts`, `frontend/src/utils/navigation.ts`, `frontend/src/services/api.ts`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/pages/ChatPage.tsx`, `frontend/src/pages/SecurityPage.tsx`, `frontend/src/App.tsx`, `frontend/tests/App.test.tsx`
- Root: `.env.example`, `DEVELOPMENT_PROGRESS.md`, `CHANGELOG.md`, `README.md`

### Dependencies Added
- **Backend:** `firebase-admin==7.8.0` (`google-cloud-firestore==2.34.2`, `google-cloud-storage==3.17.3`, `pyjwt==2.15.1`)
- **Frontend:** `firebase` modular Web SDK

### Configuration Requirements
- Firebase Auth & Firestore are ready to activate by setting `FIREBASE_PROJECT_ID`, `GOOGLE_APPLICATION_CREDENTIALS` (or `FIREBASE_AUTH_EMULATOR_HOST`), `NOVA_ALLOWED_USER_EMAILS` in `backend/.env`, and `VITE_FIREBASE_*` in `frontend/.env.local`. When blank, NOVA accurately reports `Local Dev (Unconfigured)`.

### Test Results (Phase 3)
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (Phases 1–3) | **Passed** | 19/19 passed (including 401 unauth, 401 invalid token, 403 allowlist, cross-user 404 isolation, semantic memory CRUD/hard-delete, secret/poisoning 400 blocks, temporary chat, Firestore/Storage rules assertions) |
| Backend Ruff Lint | **Passed** | 0 errors |
| Live `gemini-embedding-001` Memory API Check | **Passed** | Created real dense embedding, semantic recall `match=0.5314`, secret guard `400 MEMORY_SENSITIVE_CONTENT_BLOCKED`, hard-delete `0` remaining |
| Frontend Vitest (Phases 1–3) | **Passed** | 5/5 passed (including Memory dashboard rendering & Temporary Conversation Mode toggle) |
| Frontend ESLint & TypeScript + Vite Build | **Passed** | 0 errors, 0 warnings |
| Firebase Emulator CLI Live Rules Run | **Not Tested** | `firebase-tools` CLI not installed locally; rules verified statically in unit tests and Emulator config committed in `firebase/firebase.json` |

### Security Checks (Phase 3)
- [x] Unauthenticated requests rejected (`401`) when Firebase Auth enforced
- [x] Invalid Firebase ID tokens rejected (`401`)
- [x] Unauthorised accounts rejected by `NOVA_ALLOWED_USER_EMAILS` (`403`)
- [x] Cross-user ownership isolation verified (`404`) across conversations and memories
- [x] Secrets, passwords, API keys, and private keys blocked from memory (`400`)
- [x] Prompt-injection / memory-poisoning payloads blocked (`400`)
- [x] Hard-deleted memories never resurface in vector search
- [x] Restrictive owner-scoped `firestore.rules` & `storage.rules` committed

### Known Issues
- Live Firebase cloud authentication awaits user-supplied Firebase project credentials (or local `firebase emulators:start` via `firebase-tools`).

### Completion Percentage
**100%** (Phase 3 Firebase & NOVA Memory complete)

---

## Phase 4 — NOVA System (Windows 11 Desktop Companion)

### Implemented Features
- [x] Loopback-only (`127.0.0.1:8765`) Windows Desktop Companion (`desktop-companion/server.py`) with shared secret header authentication (`X-NOVA-Companion-Token`), zero unrestricted shell endpoints
- [x] Real `psutil==7.2.2` hardware telemetry (`monitoring/telemetry.py`: CPU, RAM, disk, battery, network bytes, uptime, running processes, OS metadata — never fabricated)
- [x] Strict allowlisted application launcher (`tools/app_launcher.py`: VS Code, Calculator, Notepad, File Explorer, Browser, Settings, Spotify)
- [x] Sandboxed file intelligence (`tools/file_intel.py`: approved roots only, path-traversal blocking, duplicate file SHA-256 detection) and automated system diagnostics (`tools/diagnostics.py`)
- [x] Backend proxy service (`backend/app/services/system_companion.py`, `backend/app/api/system_routes.py`), activated `nova_system` agent, and live **System Monitor** (`SystemMonitorPage.tsx`) with Recharts CPU/RAM telemetry and one-click Disconnect toggle

### Test Results (Phase 4)
- Companion Pytest (`desktop-companion/tests/test_companion.py`): **4/4 passed** (auth enforcement, real psutil telemetry, allowlist blocking, sandbox path-traversal protection)
- Backend Pytest, Ruff, Frontend Vitest, ESLint, Vite build: **All passed**

---

## Phase 5 — NOVA Personal and Office

### Implemented Features
- [x] Persistent SQLite `PersonalOfficeStore` (`backend/app/services/personal_store.py`): tasks with natural-language parser, subtasks, priorities, due dates, overdue detection, recurrence, timezone-aware reminders, daily reflections, and approval-gated proposals
- [x] Honest Google Workspace OAuth integration layer (`backend/app/integrations/google_workspace.py`): least-privilege scope declarations, real OAuth consent URL builder when configured, honest `Unconfigured` / `Revoked` status when absent, and `<untrusted_email>` prompt-injection isolation
- [x] Backend routes (`backend/app/api/personal_office_routes.py`), activated `nova_personal` & `nova_office` agents, and frontend **My Day** (`MyDayPage.tsx`), **Tasks & Reminders** (`TasksPage.tsx`), and **Calendar / Email** (`OfficePage.tsx`)

### Test Results (Phase 5)
- Backend Pytest (`tests/test_phase5_personal_office.py` + regression): **21/21 passed**
- Ruff, Frontend Vitest (5/5), ESLint, Vite build: **All passed**

---

## Phase 6 — Multi-Agent Intelligence

### Implemented Features
- [x] Compiled LangGraph `StateGraph` Multi-Agent Orchestrator (`backend/app/agents/orchestrator.py`): classify -> plan -> enforce least-privilege permissions -> bounded specialist execution -> synthesize, persisted in SQLite `agent_runs`
- [x] **NOVA Docs Secure RAG** (`backend/app/services/docs_rag.py`): PDF (`pypdf`), DOCX (`python-docx`), XLSX (`openpyxl`), CSV, TXT, and Markdown extraction with page/section references, chunking, prompt-injection detection & untrusted isolation, confidentiality consent flag, and source-attributed semantic retrieval
- [x] **NOVA Guard** (`backend/app/agents/specialists.py`): Defensive SOC log triage with MITRE ATT&CK technique mapping (`T1110`, `T1078`, `T1059`, `T1046`) and preliminary ISO 27001 / SOC 2 / CREST GRC control gap mapper
- [x] **NOVA Scholar** (6 structured certification/study tracks + persistent spaced-repetition flashcards), **NOVA Life** (non-medical habit & streak tracker), **NOVA Research** (honest search provider status separating retrieved evidence from AI reasoning — zero fabricated citations), and **NOVA Dev** (activated in registry)
- [x] Phase 6 API routes (`backend/app/api/agents_routes.py`) and full interactive frontend modules (`DocumentsPage.tsx`, `CybersecurityPage.tsx`, `IntelligenceModulesPage.tsx`, and live LangGraph Multi-Agent Runner in `AgentsPage.tsx`)

### Dependencies Added
- **Backend:** `langgraph==1.2.25`, `pypdf==7.3.0`, `python-docx==1.2.0`, `openpyxl==3.1.5`

### Test Results (Phase 6)
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (Phases 1–6) | **Passed** | 23/23 passed (including LangGraph orchestration, NOVA Docs PDF/TXT RAG + injection flagging, NOVA Guard SOC/GRC, Scholar flashcards, Life habits, Research honest unconfigured status) |
| Backend Ruff Lint | **Passed** | 0 errors |
| Frontend Vitest (Phases 1–6) | **Passed** | 5/5 passed |
| Frontend ESLint & TypeScript + Vite Build | **Passed** | 0 errors, 0 warnings |
| Live External Web Search (Tavily / Brave) | **Not Tested** | Requires external `TAVILY_API_KEY` or `BRAVE_SEARCH_API_KEY`; honestly reported as `Unconfigured` |

### Completion Percentage
**100%** (Phase 6 Multi-Agent Intelligence complete)

---

## Phase 7 — NOVA Auto, Approval Centre & Global Emergency Stop

### Implemented Features
- [x] Persistent SQLite `AutoApprovalEngine` (`backend/app/services/auto_engine.py`) with `workflows`, `workflow_runs`, `approvals`, and `system_control` tables plus background asyncio scheduler loop in FastAPI `lifespan`
- [x] Duplicate-execution locking (`409 WORKFLOW_ALREADY_RUNNING`), timezone-aware quiet-hours enforcement (`skipped_quiet_hours`), and one-click proactive workflow templates
- [x] Human-in-the-loop **Approval Centre** with canonical SHA-256 exact-argument binding (`409 APPROVAL_ARGUMENT_MISMATCH`), zero agent self-approval (`403 AGENT_SELF_APPROVAL_BLOCKED`), single-use replay prevention (`409 APPROVAL_REPLAY_BLOCKED`), and expiry enforcement (`410 APPROVAL_EXPIRED`)
- [x] Persisted **Global Emergency Stop** (`POST /api/v1/emergency-stop` & `/resume`) cancelling active runs, pausing workflows, blocking multi-agent / workflow / app launch execution with `423 EMERGENCY_STOP_ACTIVE`, and requiring explicit manual resumption
- [x] Activated `nova_auto` agent (`11/12` agents active), built `AutomationsPage.tsx` and `ApprovalCentrePage.tsx`, wired persistent top-bar **Emergency Stop** control and `NovaCore` `awaiting_approval` / `error` state binding in `App.tsx`

### Test Results (Phase 7)
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (Phases 1–7) | **Passed** | 26/26 passed (quiet hours, duplicate-run lock, exact SHA-256 arg binding, agent self-approval block, replay block, expiry, Emergency Stop 423 + manual resume) |
| Backend Ruff Lint | **Passed** | 0 errors |
| Frontend Vitest (Phases 1–7) | **Passed** | 5/5 passed |
| Frontend ESLint & TypeScript + Vite Build | **Passed** | 0 errors, 0 warnings |

### Completion Percentage
**100%** (Phase 7 NOVA Auto & Approval Centre complete)

---

## Phase 8 — Advanced Features, Security and Deployment (`v1.0.0`)

### Implemented Features
- [x] **NOVA Vision** (`POST /api/v1/vision/analyze`, `VisionPage.tsx`): Consent-gated screenshot/image upload (PNG/JPEG/WebP, max 10 MB) + optional explicit webcam snapshot with visible active-camera indicator and instant off/delete controls, zero disk retention (`image_retained_on_disk: false`), OCR & UI troubleshooting modes; activated `nova_vision` (**12/12 agents active**)
- [x] **Local AI Mode (Ollama)** (`backend/app/services/ollama_service.py`, `GET /api/v1/local-ai/status`, `POST /api/v1/local-ai/chat`, Settings panel): Honest `Online`/`Offline` detection with hardware compatibility guidance and on-device local prompt execution
- [x] **Real Analytics Dashboard** (`GET /api/v1/analytics/summary`, `AnalyticsPage.tsx`): Queries genuine persisted SQLite metrics (tasks, habits, flashcards, measured tokens vs clearly labelled *estimated* USD cost, agent success rate, workflows, pending approvals, security events, and recorded daily activity chart — zero synthetic metrics)
- [x] **PWA Support & Offline Shell Caching** (`frontend/public/sw.js`, `frontend/public/manifest.webmanifest`, service worker registration in `frontend/src/main.tsx`)
- [x] **Final Documentation & Version Release (`1.0.0`)**: `docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md`, `docs/AGENT_PERMISSIONS.md`, `README.md`, `CHANGELOG.md`, `DEVELOPMENT_PROGRESS.md`, `.env.example`

### Final Verification Matrix (`v1.0.0`)
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (Phases 1–8) | **Passed** | 29/29 passed |
| Desktop Companion Pytest (`desktop-companion/tests`) | **Passed** | 4/4 passed |
| Ruff Lint (`app tests ../desktop-companion`) | **Passed** | 0 errors |
| Frontend Vitest (`tests/App.test.tsx`) | **Passed** | 5/5 passed |
| Frontend ESLint (`eslint src tests`) | **Passed** | 0 errors, 0 warnings |
| Frontend TypeScript + Vite Build (`tsc -b && vite build`) | **Passed** | 0 errors |
| Live Local Stack Smoke Check (`:8000`, `:8765`, `:5173`) | **Passed** | v1.0.0, 12/12 active agents, real psutil telemetry, genuine analytics |
| Physical Microphone / Webcam Hardware Capture | **Not Tested** | Requires live user hardware devices; media/permission/denial paths tested via mocks & consent gates |
| Live Firebase Cloud Auth / Google OAuth / Tavily / Local Ollama Runtime | **Not Tested** | External credentials / Ollama daemon not configured locally; honestly reported as `Unconfigured` / `Offline` |

### Completion Percentage
**100%** (All 8 Phases of NOVA AI v1.0.0 complete)

---

## AI Reliability & Intelligence Upgrade (v1.0.1)

### Root Cause Resolved
- **Upstream 503 Origin**: Live probes (`google-genai==1.75.0`) and backend logs confirmed Google upstream returned `503 UNAVAILABLE` ("experiencing high demand") on `gemini-3.8-flash`/`gemini-3.5-flash`, `504 DEADLINE_EXCEEDED` on `gemini-3.6-flash`/`3.7-flash`, and `429 RESOURCE_EXHAUSTED` on `gemini-4-neon`/`4-carbon` (free-tier quota), while `gemini-2.5-flash` (488ms), `gemini-3.5-flash-lite` (575ms), `gemini-flash-lite-latest`, and `gemini-3.1-flash-lite` were live (`200 OK`).
- **Misleading Status Fixed**: Replaced single `AI Connected` badge (which only checked key presence) with 12 genuine operational states (`Unconfigured`, `AI Configured`, `Connecting`, `AI Operational`, `Processing`, `Retrying`, `Fallback Active`, `Service Degraded`, `Rate Limited`, `Authentication Failed`, `Provider Unavailable`, `Backend Offline`).
- **SDK Retry Stacking & React StrictMode Duplicate Sends Fixed**: Disabled duplicate SDK retries (`HttpRetryOptions(attempts=1)`) in favour of NOVA's bounded exponential-backoff router, and added `inFlightRef` + `reuse_last_user_message` duplicate-message protection in `ChatPage.tsx` and `/api/v1/chat*`.

### Implemented Features
- [x] Dynamic model discovery via official `client.models.list()` (`GET /api/v1/models?refresh=true`) filtering out TTS/image/transcribe/robotics/retired models and tracking per-model runtime health
- [x] Reusable `ModelRouter` (`backend/app/services/model_router.py`) supporting `auto`, `fast`, `balanced`, `advanced`, and `manual` modes, configurable fallback chains, automatic fallback toggle, and quota-safe routing
- [x] Bounded exponential backoff with ±25% jitter, provider `Retry-After` parsing, total time cap, cancellation support, and strict partial-stream protection (`AI_STREAM_INTERRUPTED` — never silently restarts mid-stream)
- [x] Modular `AIProviderInterface` & `ProviderRegistry` (`backend/app/services/ai_providers.py`) for Gemini (primary), Ollama (optional local), and OpenAI (optional future, disabled by default)
- [x] **AI Diagnostics Dashboard** & live **Test AI Connection** (`GET /api/v1/ai/diagnostics`, `POST /api/v1/ai/test-connection`) inside Settings
- [x] Chat UI upgrades: live retry progress, fallback active banner, **Retry Response** button preserving original user message without duplicates, actual model used shown under every reply, and routing mode selector

### Reliability Test Results
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (including `tests/test_ai_reliability.py`) | **Passed** | `33/33` passed (mocked 503 retry, fallback routing, all-unavailable, 401 auth, 429 quota, 404 unsupported, mid-stream interruption, cancellation, duplicate-message prevention, secret redaction) |
| Backend + Companion Ruff Lint | **Passed** | `0` errors |
| Frontend Vitest + ESLint + `tsc -b && vite build` | **Passed** | `5/5` tests, `0` lint warnings/errors, clean production build |
| Live Gemini API Verification (`127.0.0.1:8000`) | **Passed** | Discovered 19 chat models via live API; strict `gemini-3.8-flash` accurately reported `Service Degraded` (`AI_PROVIDER_OVERLOADED`), fallback routed to `gemini-3.5-flash-lite` in 877ms (`Fallback Active`), live SSE stream succeeded cleanly |

---

## NOVA AI V2.0 — Complete Autonomous Personal Intelligence System (`v2.0.0`)

### Implemented V2.0 Upgrades Across Phases 1–8
- [x] **Git Checkpoint**: Tagged clean baseline at `v1.0.1-pre-v2-checkpoint` (`0460cd2`)
- [x] **Phases 1–2 V2.0**: Expanded `NovaCore` to all 13+ V2.0 states (`retrying`, `fallback_active`, `synchronising`, `connected_remotely`, `emergency_stopped`), added optional Light Theme toggle, `Local Intelligence` routing mode, `GET /api/v1/providers`, `POST /api/v1/diagnostics/ai`, `POST /api/v1/voice/command`, and V2.0 startup readiness checks (`Automation Engine`, `Mobile Sync`)
- [x] **Phase 3 V2.0**: Owner-scoped cross-device sync (`GET /api/v1/sync/status`, `POST /api/v1/sync/push`) with idempotency duplicate prevention, timestamp conflict detection, and strict blocking of queued sensitive external actions (`skipped_sensitive_requires_revalidation`)
- [x] **Phase 7 V2.0 (NOVA Automation Studio)**: Natural-Language Automation Creator (`POST /api/v1/workflows/from-nl`), Dry-Run Preview (`POST /api/v1/workflows/test`), Pause/Cancel & `/api/v1/workflow-runs`, and HMAC-SHA256 + timestamp + single-use nonce replay-protected webhooks (`POST /api/v1/workflows/{id}/webhook`)
- [x] **Phase 8 V2.0 (NOVA Mobility)**: Connected Devices (`ConnectedDevicesPage.tsx`), short-lived single-use device pairing & instant revocation (`403 DEVICE_REVOKED`), Mobile Access & privacy-safe Notification Centre (`MobileAccessPage.tsx`), 7-tab mobile bottom navigation bar, `GET /api/v1/security/events`, unified `scripts/start-nova.ps1`, and `docs/MOBILE_AND_PAIRING.md`

### V2.0 Verification Matrix (`v2.0.0`)
| Suite | Status | Notes |
| --- | --- | --- |
| Backend Pytest (Phases 1–8 + Reliability + V2.0 Mobility/Automation) | **Passed** | `36/36` passed |
| Desktop Companion Pytest | **Passed** | `4/4` passed |
| Ruff Lint (`app tests ../desktop-companion`) | **Passed** | `0` errors |
| Frontend Vitest + ESLint + `tsc -b && vite build` | **Passed** | `5/5` tests, `0` lint warnings/errors, clean production build |
| Physical Android/iOS Device & Cloud Push (FCM/APNs) | **Not Tested** | Requires physical smartphone over HTTPS & Firebase Cloud Messaging credentials; PWA manifest, service worker, mobile bottom nav & lock-screen safe notification API verified locally |
