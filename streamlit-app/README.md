# NOVA AI V2.0 — Streamlit App (Local + Streamlit Community Cloud)

`streamlit-app/app.py` runs in **two automatic modes**:

1. **Local Full Mode (on your Windows PC)** — Connects automatically to your local NOVA FastAPI backend (`http://127.0.0.1:8000`), giving you local **Ollama (`gemma3:4b`, `llama3`, `mistral`)**, **Google Gemini**, **Windows Desktop Companion** (live CPU/RAM/Battery + allowlisted app launching), and persistent SQLite storage.
2. **Standalone Cloud Mode (on Streamlit Community Cloud)** — Automatically activates when no local FastAPI server is reachable, using `google-genai`, `edge-tts`, Open-Meteo weather, Google News RSS, PDF/DOCX/XLSX RAG, tasks, memory, approvals, and Emergency Stop directly inside Streamlit!

## Deploy Live on Streamlit Community Cloud (`share.streamlit.io`)

1. Sign in at **https://share.streamlit.io** with your GitHub account (`Reboot2901`).
2. Click **Create app → Deploy a public/private app from GitHub**:
   - **Repository**: `Reboot2901/nova-ai`
   - **Branch**: `main`
   - **Main file path**: `streamlit-app/app.py`
3. Click **Advanced settings → Secrets** and paste (never commit keys to Git):

```toml
GEMINI_API_KEY = "paste-your-gemini-api-key-here"
# Optional: protect your public URL with a private passcode
NOVA_ACCESS_CODE = "choose-a-strong-passcode"
```

4. Click **Deploy**. Streamlit Community Cloud automatically installs `streamlit-app/requirements.txt` and launches your live `https://<your-app>.streamlit.app` website!

## Run Locally on Windows

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-streamlit.ps1
```
