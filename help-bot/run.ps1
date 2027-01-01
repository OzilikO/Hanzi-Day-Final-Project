# Starts the help bot on this computer without Docker (development).
#   powershell -ExecutionPolicy Bypass -File .\run.ps1
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements-dev.txt
}
.venv\Scripts\python.exe serve.py
