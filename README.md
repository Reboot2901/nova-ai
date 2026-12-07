# NOVA AI — Neural Optimised Virtual Assistant

> **Your world. Intelligently connected.**

NOVA AI is a private, modular, security-first personal autonomous AI assistant built for Windows 11 and responsive web/PWA devices. Developed using a strict 8-phase engineering cadence, **Phase 1 (NOVA Foundation)**, **Phase 2 (NOVA Voice)**, and **Phase 3 (Firebase & NOVA Memory)** are complete and verified.

---

## Phase 1 Preview Screenshots

| Command Centre (Live Readiness & NOVA Core) | Settings & Preferences |
| --- | --- |
| ![NOVA Command Centre](docs/screenshots/command-centre-phase1.png) | ![NOVA Settings](docs/screenshots/settings-phase1.png) |

---

## Architecture Overview

```mermaid
flowchart LR
    U["User (Web / Mobile PWA)"] --> FE["React + TypeScript + Vite Frontend\n(127.0.0.1:5173)"]
    FE -->|"REST & SSE (/api/v1)"| API["FastAPI Backend\n(127.0.0.1:8000)"]
    API --> SEC["Phase 1 Security Layer\nCORS · Rate Limit · Size Cap · Secret Redaction"]
    SEC --> CORE["NOVA Core\n(Phase 1 Active Agent)"]
    CORE --> GEMINI["Google Gemini API\n(Official google-genai SDK)"]
    CORE --> DB["Local SQLite Dev Storage\n(Migrates to Cloud Firestore in Phase 3)"]
    CORE -.->|"Phases 4–8"| AGENTS["11 Specialised Agents\nPersonal · Guard · Vision · Research · System\nScholar · Office · Life · Dev · Docs · Auto"]
```

---

## Implemented Features (Phase 1 — NOVA Foundation)

- **Original NOVA Visual Identity**: Space-navy glassmorphism palette (`#070B14`, `#0D1525`, `#111C2E`, electric cyan `#00D9FF`), responsive across `320px`, `375px`, `768px`, `1024px`, and `1440px` widths, with PWA manifest support.
- **Animated NOVA Intelligence Core**: Custom 4-point star, concentric counter-rotating orbital rings, holographic crosshair grid, and waveform strip supporting all 9 real operational states (`standby`, `listening`, `thinking`, `speaking`, `executing`, `awaiting_approval`, `success`, `offline`, `error`) with configurable intensity and `prefers-reduced-motion` support.
- **Real Readiness Startup Sequence**: Skippable boot diagnostics backed by live `GET /api/v1/system/readiness` probes. Displays authentic service status (`Online`, `Configured`, `Unconfigured`, `Local SQLite`, `Offline (Phase 4)`, `Active`) without fabricated statuses.
- **Main Command Centre**: Time-aware greeting, live clock, NOVA Core, quick command bar, customizable dashboard widgets, real System Readiness matrix, Agent Network rollout chart, recent conversations, and live audit log feed.
- **Full AI Chat Workspace**:
  - Official `google-genai` Python SDK integration supporting `gemini-3.8-flash` (default), `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-4-neon`, and `gemini-4-carbon`.
  - Server-Sent Events (`POST /api/v1/chat/stream`) token streaming with live **Stop Generating** (`AbortController`), **Regenerate Response**, and one-click **Copy** for both full replies and syntax-styled code blocks.
  - Persistent local SQLite conversation history with **New**, **Search**, **Inline Rename**, and **Delete**.
  - Safe Phase 1 text/code file attachment preview (`POST /api/v1/attachments/preview`) wrapped in `<untrusted_attachment>` prompt-injection delimiters, with binary documents (`.pdf`, `.docx`, `.xlsx`) transparently labelled as pending Phase 6 (NOVA Docs).
- **20-Module Navigation Shell**: Active Phase 1 modules (`Command Centre`, `AI Chat`, `AI Agents`, `Activity Logs`, `Security`, `Settings`) plus honest roadmap panels for upcoming Phases 2–8 with zero non-functional buttons or fake data.
- **Security-by-Design (Phase 1)**: Server-side-only API keys, explicit CORS allowlist, per-IP sliding-window rate limiting, payload size caps, HTTP security headers, secret-redacting logging, and deny-by-default placeholder Firebase rules.

## Implemented Features (Phase 2 — NOVA Voice)

- **Two-Way Voice Console (`Voice Assistant`)**: Push-to-talk (`Alt+V`), live interim transcription, silence detection auto-stop, optional continuous conversation mode, and instant voice interruption (barge-in).
- **Multi-Language Neural TTS & STT**: `edge-tts` neural MP3 synthesis (`POST /api/v1/voice/speak`) and in-memory Gemini multimodal audio STT (`POST /api/v1/voice/transcribe`) with automatic browser Web Speech API fallbacks across English (US/IN/UK), Tamil (`ta-IN`), Malayalam (`ml-IN`), Telugu (`te-IN`), and Hindi (`hi-IN`).
- **Audio-Reactive NOVA Core**: Live Web Audio API `AnalyserNode` frequency levels animate the NOVA Intelligence Core waveform in real time during listening and speech playback.
- **Voice Privacy & Consent-Gated Wake Word**: Zero raw-audio retention on disk, toggleable cloud vs local browser-only speech processing, individual transcript deletion, persistent top-bar **Mic Active** indicator with instant **Mic Off** switch, and explicit consent dialog before enabling optional local `"Hey NOVA"` wake-word detection.

## Implemented Features (Phase 3 — Firebase & NOVA Memory)

- **Firebase Auth & Ownership Isolation**: Server-side Firebase Admin ID token verification (`GET /api/v1/auth/status`), authorised user email allowlist (`NOVA_ALLOWED_USER_EMAILS`), frontend **AuthGate** (Email/Password, Google Sign-In, Password Reset, Logout), owner-scoped storage, and restrictive Firestore/Storage rules + Emulator Suite config (`firebase/`). Runs transparently in single-user local dev mode when Firebase credentials are not configured.
- **Semantic NOVA Memory (`Memory`)**: Live `gemini-embedding-001` dense embeddings (with offline semantic fallback), top-K relevant memory recall injected into NOVA Core, secret/password exclusion and prompt-injection poisoning guards, retention expiry, simultaneous hard-delete across store & vectors, JSON export, **Temporary Conversation Mode**, and user-approved `"Save to NOVA Memory"` chat prompts.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 19, TypeScript, Vite 6, Tailwind CSS v4, Framer Motion, Lucide React, Recharts, `react-markdown`, `remark-gfm`, PWA Manifest |
| **Backend** | Python 3.12+, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `google-genai` SDK, SQLite (Phase 1 local storage) |
| **Testing & QA** | Pytest, Ruff, Vitest, React Testing Library, ESLint, TypeScript `tsc`, GitHub Actions CI |
| **Upcoming Phases** | Phase 2 Voice (Whisper / Edge TTS) · Phase 3 Firebase Auth & Firestore + NOVA Memory · Phase 4 Windows Companion (`psutil`) · Phase 5 Google Calendar/Gmail/Drive · Phase 6 LangGraph Multi-Agent & RAG · Phase 7 NOVA Auto & Approval Centre · Phase 8 NOVA Vision & Ollama |

---

## Prerequisites (Windows 11)

- **Python 3.11+** and **[uv](https://docs.astral.sh/uv/)** (or `pip`)
- **Node.js 22+ LTS** (verified with Node.js v26.14.0 LTS)
- **Git**
- **Google Gemini API Key** (free or billed tier from [Google AI Studio](https://aistudio.google.com/apikey)) for live AI responses

---

## Quick Start (Windows 11 PowerShell)

### 1. Configure Environment Variables

Copy `.env.example` to `backend/.env` and add your Gemini API key:

```powershell
Copy-Item .env.example backend\.env
```

Edit `backend\.env` and set:

```env
GEMINI_API_KEY=your_google_ai_studio_key_here
NOVA_DEFAULT_MODEL=gemini-3.8-flash
```

> **Security Note:** Never put `GEMINI_API_KEY` inside `frontend/.env` or commit `.env` files to Git. If `GEMINI_API_KEY` is left blank, NOVA starts cleanly and clearly displays `AI Provider: Unconfigured` with setup instructions.

### 2. Start Backend (`http://127.0.0.1:8000`)

```powershell
cd backend
uv venv .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

OpenAPI interactive docs are available at `http://127.0.0.1:8000/docs`.

### 3. Start Frontend (`http://127.0.0.1:5173`)

> On Windows PowerShell with default `Restricted` execution policy, invoke `npm.cmd` instead of `npm`.

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Or launch both together using the convenience script:

```powershell
powershell.exe -ExecutionPolicy Bypass -File .\scripts\start-dev.ps1
```

---

## Running Automated Tests & Linters

### Backend (Pytest + Ruff)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\ruff.exe check app tests
```

### Frontend (Vitest + ESLint + TypeScript/Vite Build)

```powershell
cd frontend
npm.cmd run test
npm.cmd run lint
npm.cmd run build
```

---

## API Endpoints (Phase 1 `/api/v1`)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Liveness, version, uptime, SQLite status |
| `GET` | `/api/v1/auth/status` | Active auth mode (Firebase vs Local Dev) & signed-in user |
| `GET` | `/api/v1/system/readiness` | Real subsystem connectivity & setup guidance |
| `GET` | `/api/v1/models` | Configured Gemini model catalog |
| `GET` | `/api/v1/agents` | Registry of all 12 NOVA agents & rollout status |
| `GET` / `PUT` | `/api/v1/preferences` | Persistent user identity, model, tone & motion settings |
| `GET` / `POST` | `/api/v1/conversations` | List/search or create conversations |
| `GET` / `PATCH` / `DELETE` | `/api/v1/conversations/{id}` | Read, rename/re-model, or delete a conversation |
| `POST` | `/api/v1/chat` | Non-streaming multi-turn Gemini completion |
| `POST` | `/api/v1/chat/stream` | Server-Sent Events (SSE) streaming chat |
| `POST` | `/api/v1/conversations/{id}/regenerate` | Regenerate the last assistant turn via SSE |
| `POST` | `/api/v1/attachments/preview` | Safe Phase 1 text preview & file validation |
| `GET` | `/api/v1/voice/config` | Voice languages, 15 neural profiles & privacy capabilities |
| `POST` | `/api/v1/voice/transcribe` | In-memory audio STT (zero raw-audio retention) |
| `POST` | `/api/v1/voice/speak` | Neural Edge TTS MP3 audio synthesis |
| `DELETE` | `/api/v1/conversations/{id}/messages/{message_id}` | Delete an individual chat/voice transcript message |
| `GET` / `POST` / `DELETE` | `/api/v1/memory` | Semantic search/list, create (with safety guards), or clear memories |
| `PATCH` / `DELETE` | `/api/v1/memory/{id}` | Edit or hard-delete a memory & its embedding vector |
| `GET` | `/api/v1/memory/export` | Export all owner-scoped memories as JSON |
| `GET` | `/api/v1/activity` | Real backend audit log entries |

---

## Documentation & Trackers

- [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) — 8-phase engineering progress tracker
- [SECURITY.md](SECURITY.md) — Security-by-design controls and credential rotation guide
- [CHANGELOG.md](CHANGELOG.md) — Version history
- [docs/PHASE_1_PLAN.md](docs/PHASE_1_PLAN.md) — Phase 1 implementation blueprint

---

## Troubleshooting

- **`npm.ps1 cannot be loaded because running scripts is disabled`**: Use `npm.cmd` (for example `npm.cmd run dev`) in Windows PowerShell.
- **`AI Provider: Unconfigured` in Startup / Command Centre**: Set `GEMINI_API_KEY` in `backend/.env` and restart the FastAPI backend.
- **Backend unreachable**: Confirm `uvicorn` is running on `http://127.0.0.1:8000` and that `NOVA_ALLOWED_ORIGINS` includes your frontend URL (`http://127.0.0.1:5173` / `http://localhost:5173`).

---

## Known Limitations (Phase 1 Scope)

- Local SQLite storage is active in Phase 1; Firebase Authentication, backend ID token validation, Cloud Firestore, and NOVA Memory arrive in **Phase 3**.
- Voice input/output (`Phase 2`), Windows hardware telemetry & app launching (`Phase 4`), Google Calendar/Gmail/Drive (`Phase 5`), full multi-agent LangGraph orchestration & binary PDF/DOCX RAG (`Phase 6`), scheduled workflows & Approval Centre (`Phase 7`), and NOVA Vision / Ollama local AI (`Phase 8`) are intentionally phase-gated and clearly labelled in the UI.
