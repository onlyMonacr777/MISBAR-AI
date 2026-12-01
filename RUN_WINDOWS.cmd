@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Create environment first using: py -3 -m venv .venv
 pause
 exit /b 1
)
start "MISBAR Platform" cmd /k "set PORT=5056 && .venv\Scripts\python.exe app.py"
start "Independent Demo Store" cmd /k ".venv\Scripts\python.exe demo_store\app.py"
echo Open: http://127.0.0.1:5056/dashboard#store-connection
echo Store: http://127.0.0.1:5057
pause
