# NOVA AI — Local & Private Deployment Guide (`v1.0.0`)

NOVA AI defaults to **private local Windows 11 development** (`127.0.0.1`). Do not expose NOVA publicly on the internet without enabling Firebase Authentication, HTTPS/TLS termination, strict `NOVA_ALLOWED_USER_EMAILS`, and explicit user approval.

## 1. Local Windows 11 Full Stack Startup

### Backend (`http://127.0.0.1:8000`)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Windows Desktop Companion (`http://127.0.0.1:8765`)
```powershell
powershell.exe -ExecutionPolicy Bypass -File .\scripts\start-companion.ps1
```

### Frontend Web / PWA (`http://127.0.0.1:5173`)
```powershell
cd frontend
npm.cmd run dev
```

## 2. Optional Cloud & Integration Configuration

| Feature | Required Environment Variables | Behaviour When Unset |
| --- | --- | --- |
| Google Gemini AI & Vision | `GEMINI_API_KEY` in `backend/.env` | Clearly shown as `Unconfigured` with setup hint |
| Firebase Auth & Firestore | `FIREBASE_PROJECT_ID`, `GOOGLE_APPLICATION_CREDENTIALS`, `NOVA_AUTH_REQUIRED=true`, `NOVA_ALLOWED_USER_EMAILS` + `VITE_FIREBASE_*` | Runs in transparent `Local Dev Mode` |
| Google Calendar / Gmail / Drive | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | Shows `Unconfigured` with least-privilege scope explanation |
| Live Web Search (NOVA Research) | `TAVILY_API_KEY` or `BRAVE_SEARCH_API_KEY` | Clearly separates conceptual reasoning with zero fabricated links |
| Local AI Mode (Ollama) | Install Ollama & pull e.g. `ollama pull llama3.2`; optional `OLLAMA_BASE_URL` | Shows `Ollama Offline` with hardware note |

## 3. Deploying Firebase Security Rules (Optional)

Before connecting a cloud Firebase project, deploy the restrictive owner-scoped rules in `firebase/`:

```powershell
firebase deploy --only firestore:rules,firestore:indexes,storage --project YOUR_PROJECT_ID
```

## 4. Production Build Verification

```powershell
cd frontend
npm.cmd run build
```

The built PWA static bundle (`frontend/dist/`, including `manifest.webmanifest` and `sw.js`) can be served behind HTTPS (e.g., Firebase Hosting or local Caddy/Nginx reverse proxy) while keeping the FastAPI backend private and never exposing `GEMINI_API_KEY` or `NOVA_COMPANION_TOKEN` to the client bundle.
