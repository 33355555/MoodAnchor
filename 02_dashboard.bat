@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
start "" ".venv\Scripts\pythonw.exe" "dashboard\wearable_dashboard.py"
if errorlevel 1 pause
exit /b
:missing
echo Run 01_setup.bat first.
pause
exit /b 1
