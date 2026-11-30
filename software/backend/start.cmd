@echo off
cd /d "%~dp0"
if exist "D:\Android\Sdk\platform-tools\adb.exe" "D:\Android\Sdk\platform-tools\adb.exe" reverse tcp:6006 tcp:6006
python coze_local_backend.py --interactive
if errorlevel 1 echo Backend startup failed. Check configuration and port 6006.
pause
