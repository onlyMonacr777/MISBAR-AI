Set-Location $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) { py -3 -m venv .venv; & '.venv\Scripts\python.exe' -m pip install -r requirements.txt }
$env:PORT='5056'
Start-Process powershell -ArgumentList '-NoExit','-Command',"`$env:PORT='5056'; Set-Location '$PSScriptRoot'; & '.venv\Scripts\python.exe' app.py"
Start-Process powershell -ArgumentList '-NoExit','-Command',"Set-Location '$PSScriptRoot'; & '.venv\Scripts\python.exe' demo_store\app.py"
Write-Host 'MISBAR connect: http://127.0.0.1:5056/dashboard#store-connection'
Write-Host 'Independent demo shop: http://127.0.0.1:5057'
