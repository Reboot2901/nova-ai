<#
.SYNOPSIS
    Starts the complete NOVA AI V2.0 local stack on Windows 11:
    1. FastAPI Backend (http://127.0.0.1:8000)
    2. Windows Desktop Companion (http://127.0.0.1:8765)
    3. React/Vite Frontend PWA (http://127.0.0.1:5173)
#>
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$NodeDir = Join-Path $env:LOCALAPPDATA "Programs\nodejs"
if (Test-Path $NodeDir) { $env:Path = "$NodeDir;$env:Path" }

Write-Host "Starting NOVA AI V2.0 stack from $RepoRoot ..." -ForegroundColor Cyan

Start-Process powershell.exe -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass",
    "-Command", "Set-Location '$RepoRoot\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
)
Start-Process powershell.exe -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass",
    "-Command", "Set-Location '$RepoRoot\desktop-companion'; ..\backend\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8765"
)
Start-Process powershell.exe -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass",
    "-Command", "`$env:Path = '$NodeDir;' + `$env:Path; Set-Location '$RepoRoot\frontend'; npm.cmd run dev"
)

Write-Host "NOVA AI V2.0 launching:" -ForegroundColor Green
Write-Host "  Frontend PWA : http://127.0.0.1:5173"
Write-Host "  Backend API  : http://127.0.0.1:8000/docs"
Write-Host "  Companion    : http://127.0.0.1:8765/health"
