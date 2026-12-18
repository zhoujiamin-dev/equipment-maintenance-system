$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
& .venv/Scripts/python -m evaluation.run
if ($LASTEXITCODE) { throw 'Local evaluation failed' }
