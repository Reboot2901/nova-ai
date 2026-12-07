# Changelog

All notable changes to **NOVA AI** are documented in this file.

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
