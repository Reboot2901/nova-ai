# NOVA AI — Start React Frontend (Windows PowerShell)
$ErrorActionPreference = 'Stop'
$frontendDir = Join-Path $PSScriptRoot '..\frontend'
Set-Location $frontendDir

$localNode = Join-Path $env:LOCALAPPDATA 'Programs\nodejs'
if ((Test-Path $localNode) -and ($env:Path -notlike "*$localNode*")) {
    $env:Path = "$localNode;$env:Path"
}

if (-not (Test-Path 'node_modules')) {
    Write-Host 'Installing frontend npm dependencies...' -ForegroundColor Cyan
    npm.cmd install
}

Write-Host 'Starting NOVA AI Frontend on http://127.0.0.1:5173 ...' -ForegroundColor Cyan
npm.cmd run dev
