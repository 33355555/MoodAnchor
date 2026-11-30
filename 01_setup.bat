@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>nul
if errorlevel 1 goto usepython
py -3 -m venv .venv
goto checkvenv
:usepython
python -m venv .venv
:checkvenv
if not exist ".venv\Scripts\python.exe" goto failed
:install
".venv\Scripts\python.exe" -c "import sys, tkinter; assert sys.version_info >= (3,10), 'Python 3.10+ required'"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r dashboard\requirements.txt
if errorlevel 1 goto failed
echo Setup complete. Double-click 02_dashboard.bat.
pause
exit /b 0
:failed
echo Setup failed. Install Windows Python 3.10+ with Tcl/Tk and pip, then retry.
echo Internet access is required. See README.md.
pause
exit /b 1
