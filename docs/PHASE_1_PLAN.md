# Phase 1 Implementation Plan — NOVA Foundation

## 1. Environment & Prerequisites Check
- **Python 3.14.0**, **uv 0.13.13**, and **Git 2.53.0** are installed.
- **Node.js v26.14.0 LTS** (`npm 11.21.3`) was missing from PATH and has been installed user-locally into `%LOCALAPPDATA%\Programs\nodejs` (use `npm.cmd` in Windows PowerShell when script execution policy is Restricted).
- `GEMINI_API_KEY` is configured via `backend/.env` (never committed).

## 2. Backend Architecture (`backend/`)
- **Framework:** FastAPI + Uvicorn + Pydantic v2 + `pydantic-settings`.
- **AI Provider:** Official `google-genai` SDK (`from google import genai`) supporting current non-deprecated Gemini models (`gemini-3.8-flash` default, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-4-neon`, `gemini-4-carbon`), streaming via Server-Sent Events (`POST /api/v1/chat/stream`), and non-streaming (`POST /api/v1/chat`).
- **Local Storage:** SQLite (`backend/data/nova_local.db`) wrapped behind a clean repository layer (`conversations`, `messages`, `preferences`, `activity_logs`) with an explicit migration path to Cloud Firestore in Phase 3.
- **Security Controls (Phase 1):**
  - Explicit CORS allowlist (`NOVA_ALLOWED_ORIGINS`).
  - Sliding-window per-IP rate limiting.
  - Max request body size enforcement.
  - HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
  - Secret-redacting log filter.
  - Strict attachment allowlist + `<untrusted_attachment>` prompt-injection delimiters.
- **Endpoints (`/api/v1`):**
  - `GET /api/v1/health`
  - `GET /api/v1/system/readiness`
  - `GET /api/v1/models`
  - `GET /api/v1/agents`
  - `GET /api/v1/preferences`, `PUT /api/v1/preferences`
  - `GET /api/v1/conversations`, `POST /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `PATCH /api/v1/conversations/{id}`, `DELETE /api/v1/conversations/{id}`
  - `POST /api/v1/chat`, `POST /api/v1/chat/stream`, `POST /api/v1/conversations/{id}/regenerate`
  - `POST /api/v1/attachments/preview`
  - `GET /api/v1/activity`

## 3. Frontend Architecture (`frontend/`)
- **Stack:** React + TypeScript + Vite + Tailwind CSS + Framer Motion + Lucide React + Recharts + `react-markdown` + `remark-gfm` + PWA Web App Manifest.
- **Design System:** Deep space navy (`#070B14`, `#0D1525`, `#111C2E`), electric cyan accents (`#00D9FF`, `#38BDF8`, `#67E8F9`), high-contrast slate typography (`#E6F1FF`, `#94A3B8`), subtle glassmorphism, reduced-motion support.
- **Core Components:**
  - `NovaCore`: Animated 4-point star + concentric rotating orbital rings + holographic grid + audio-reactive waveform ring supporting all 9 real states (`standby`, `listening`, `thinking`, `speaking`, `executing`, `awaiting_approval`, `success`, `offline`, `error`).
  - `StartupSequence`: Real readiness probe display with skip button and reduced-motion support.
  - `AppShell`: Collapsible desktop sidebar + mobile slide-over drawer covering all 20 NOVA navigation modules with zero horizontal overflow across 320px–1440px.
  - `CommandCentrePage`: Greeting, live clock, NOVA Core, quick prompt input, real system readiness matrix, active agent summary, recent conversations, real activity feed, customizable widgets, and honest Phase 2–8 placeholders.
  - `ChatPage`: Full multi-turn streaming chat, conversation search/create/rename/delete, model picker, tone/length prefs, markdown/code block copy, regenerate, stop streaming, safe text attachment preview, and clear unconfigured API key guide.
  - `AgentsPage`, `ActivityLogsPage`, `SecurityPage`, `SettingsPage`, and honest `ModuleRoadmapPage` for upcoming Phases 2–8.

## 4. Verification Plan
- **Backend:** Pytest suite covering health, readiness (configured & unconfigured), CRUD conversations, streaming/non-streaming chat (mocked Gemini client), attachment validation, rate limiting, security headers, and secret redaction; Ruff lint check.
- **Frontend:** TypeScript `tsc --noEmit`, ESLint, Vitest + React Testing Library unit/component tests (NovaCore states, StartupSequence real readiness, Chat UI, Sidebar navigation).
- **Live Preview & Responsive Checks:** Start backend (`127.0.0.1:8000`) and frontend (`localhost:5173`), verify live endpoints and responsive layout widths (`320px`, `375px`, `768px`, `1024px`, `1440px`).
