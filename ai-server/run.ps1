# Start the HanziDay AI server on this computer (Windows PowerShell):
#   powershell -ExecutionPolicy Bypass -File .\run.ps1
# Download the models once before: .venv\Scripts\python.exe download_models.py

$env:PORT = "5000"
# Which model answers when the app does not choose one:
$env:DEFAULT_MODEL = "efficientdet_lite0"

# Show the address the phone must use: this computer's IPv4 address on the
# Wi-Fi / Ethernet network (192.168.x.x). Both devices must be on that network.
$ips = Get-NetIPAddress -AddressFamily IPv4 -PrefixOrigin Dhcp -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty IPAddress
foreach ($ip in $ips) {
    Write-Host "Phone URL: http://${ip}:$env:PORT" -ForegroundColor Green
}
# The browser allows the microphone only on localhost, so open the demo here.
Write-Host "Pronunciation demo: http://localhost:$env:PORT/demo" -ForegroundColor Green

& "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\app.py"
