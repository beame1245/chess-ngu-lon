@echo off
setlocal
cd /d "%~dp0"
py -3.12 -m venv .venv
if errorlevel 1 (
  echo Could not create the virtual environment. Install Python 3.12 x64 with the Python Launcher.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto :error
pip install -r requirements.txt
if errorlevel 1 goto :error
echo.
echo Setup complete. Run run_windows.bat next time.
pause
exit /b 0
:error
echo.
echo Setup failed. Check the error above.
pause
exit /b 1
