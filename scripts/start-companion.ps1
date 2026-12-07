# NOVA AI — Start Loopback Windows Desktop Companion (127.0.0.1:8765)
$ErrorActionPreference = 'Stop'
$backendPython = Join-Path $PSScriptRoot '..\backend\.venv\Scripts\python.exe'
$companionDir = Join-Path $PSScriptRoot '..\desktop-companion'
Set-Location $companionDir

Write-Host 'Starting NOVA Desktop Companion on http://127.0.0.1:8765 (loopback only)...' -ForegroundColor Cyan
& $backendPython -m uvicorn server:app --host 127.0.0.1 --port 8765
