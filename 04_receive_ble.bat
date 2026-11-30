@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" goto missing
echo Close other BT311 apps first. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -u dashboard\receive_ble.py %*
pause
exit /b
:missing
echo Run 01_setup.bat first.
pause
exit /b 1
