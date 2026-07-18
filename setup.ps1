$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venvPython = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path (Join-Path $backend '.env'))) {
    Copy-Item (Join-Path $backend '.env.example') (Join-Path $backend '.env')
}

if (-not (Test-Path $venvPython)) {
    $bundledPython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    if (Test-Path $bundledPython) {
        & $bundledPython -m venv (Join-Path $backend '.venv')
    } else {
        $pythonCommand = Get-Command py -ErrorAction SilentlyContinue
        if ($pythonCommand) {
            & $pythonCommand.Source -3 -m venv (Join-Path $backend '.venv')
        } else {
            $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
            if (-not $pythonCommand) { throw 'Python 3.11 or newer is required.' }
            & $pythonCommand.Source -m venv (Join-Path $backend '.venv')
        }
    }
}

if (-not (Test-Path $venvPython)) {
    throw 'Failed to create the Python virtual environment.'
}

& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r (Join-Path $backend 'requirements.txt')

Push-Location $frontend
try {
    npm.cmd ci
    npm.cmd run build
} finally {
    Pop-Location
}

Write-Host 'REIN demo setup completed.' -ForegroundColor Green
