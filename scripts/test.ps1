param([string]$Maven = 'mvn')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
& $Maven -f backend/equipment-server/pom.xml test
if ($LASTEXITCODE) { throw 'Java tests failed' }
if (!(Test-Path .venv/Scripts/python.exe)) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) { throw 'Python 3.12 required' }
}
& .venv/Scripts/python -m pip install -r agent/requirements.txt -r requirements-dev.txt
if ($LASTEXITCODE) { throw 'Python dependencies failed' }
& .venv/Scripts/python -m pytest -q tests
if ($LASTEXITCODE) { throw 'Python tests failed' }
Push-Location frontend/equipment-maintenance-web
try {
    npm.cmd ci
    if ($LASTEXITCODE) { throw 'npm ci failed' }
    npm.cmd run build
    if ($LASTEXITCODE) { throw 'UI build failed' }
} finally { Pop-Location }
