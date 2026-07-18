$ErrorActionPreference = 'Stop'
$backend = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw 'Backend environment is missing. Run setup.ps1 from the project root first.'
}

Set-Location $backend
& $python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

