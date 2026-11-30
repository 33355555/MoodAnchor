@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
set "BLE_NAME=BT311"
set /p "BLE_NAME=BLE device name [BT311]: "
echo Close the dashboard and disconnect phone BLE apps before continuing.
echo Press Ctrl+C to stop.
".venv\Scripts\python.exe" -u dashboard\monitor_stream.py --ble "%BLE_NAME%"
pause
exit /b
:missing
echo Run 01_setup.bat first.
pause
exit /b 1
