# NOVA AI — Launch Backend & Frontend in Separate PowerShell Windows
$ErrorActionPreference = 'Stop'
$backendScript = Join-Path $PSScriptRoot 'start-backend.ps1'
$frontendScript = Join-Path $PSScriptRoot 'start-frontend.ps1'

Start-Process powershell.exe -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', $backendScript
Start-Process powershell.exe -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', $frontendScript

Write-Host 'NOVA AI Backend (http://127.0.0.1:8000) and Frontend (http://127.0.0.1:5173) launched.' -ForegroundColor Cyan
