# Starts the cloud server on this computer (development).
#   powershell -ExecutionPolicy Bypass -File .\run.ps1
# The phone reaches it at http://<IP of this computer>:8000
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
}
$env:DJANGO_DEBUG = "1"
# The help bot on this computer: help-bot\run.ps1
if (-not $env:HELP_URL) { $env:HELP_URL = "http://127.0.0.1:5001" }
.venv\Scripts\python.exe manage.py migrate --noinput
Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -like "192.168.*" -or $_.IPAddress -like "10.*" } |
    ForEach-Object { Write-Host "Phone: http://$($_.IPAddress):8000" }
.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
