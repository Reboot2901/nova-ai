# NOVA AI — Start FastAPI Backend (Windows PowerShell)
$ErrorActionPreference = 'Stop'
$backendDir = Join-Path $PSScriptRoot '..\backend'
Set-Location $backendDir

if (-not (Test-Path '.\.venv\Scripts\python.exe')) {
    Write-Host 'Creating Python virtual environment and installing backend dependencies...' -ForegroundColor Cyan
    uv venv .venv
    uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
}

Write-Host 'Starting NOVA AI Backend on http://127.0.0.1:8000 ...' -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
