@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" goto missing
echo UART0 text log: 115200/8N1. Board TX to adapter RX, and common GND.
".venv\Scripts\python.exe" -u dashboard\receive_uart0.py %*
pause
exit /b
:missing
echo Run 01_setup.bat first.
pause
exit /b 1
