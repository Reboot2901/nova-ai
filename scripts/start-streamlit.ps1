# NOVA AI V2.0 — Launch Backend, Desktop Companion, and Streamlit App
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PyExe = Join-Path $Root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $PyExe)) {
    Write-Error "Backend Python venv not found at $PyExe. Set up backend/.venv first."
    exit 1
}

Write-Host "Starting NOVA AI V2.0 FastAPI Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process -FilePath $PyExe `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory (Join-Path $Root "backend") `
    -WindowStyle Minimized

Write-Host "Starting NOVA Desktop Companion on http://127.0.0.1:8765 ..." -ForegroundColor Cyan
Start-Process -FilePath $PyExe `
    -ArgumentList "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8765" `
    -WorkingDirectory (Join-Path $Root "desktop-companion") `
    -WindowStyle Minimized

Start-Sleep -Seconds 2
Write-Host "Launching NOVA AI Streamlit App on http://127.0.0.1:8501 ..." -ForegroundColor Green
Set-Location (Join-Path $Root "streamlit-app")
& $PyExe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
