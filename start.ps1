$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw 'Run setup.ps1 before starting the demo.'
}

Set-Location $backend
Write-Host 'REIN demo: http://localhost:8000' -ForegroundColor Cyan
& $python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

