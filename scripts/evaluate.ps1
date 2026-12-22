$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
& .venv/Scripts/python -m evaluation.run
if ($LASTEXITCODE) { throw 'Local evaluation failed' }
& .venv/Scripts/python -m evaluation.validate25
if ($LASTEXITCODE) { throw 'V2.5 validation failed' }
