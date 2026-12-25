@echo off
setlocal
cd /d "%~dp0"

echo [1/4] Checking Python 3.14 (required by the current ONNX Runtime Windows wheels)...
py -3.14 -c "import sys; print(sys.version)" >nul 2>&1
if not errorlevel 1 goto :python_ready

echo Python 3.14 is not installed. Installing it with the Python install manager...
py install 3.14
if errorlevel 1 (
  echo.
  echo [ERROR] Could not install Python 3.14 automatically.
  echo Keep Python 3.15 installed. Install Python 3.14 with the official Python installer,
  echo then run this file again.
  echo.
  pause
  exit /b 1
)

py -3.14 -c "import sys; print(sys.version)" >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python 3.14 was not detected after installation.
  echo Close this window, reopen it, and run setup_windows.bat again.
  pause
  exit /b 1
)

:python_ready
echo [2/4] Creating the project's virtual environment with Python 3.14...
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>&1
  if errorlevel 1 (
    echo Existing .venv uses a different Python version. Recreating it with Python 3.14...
    rmdir /s /q ".venv"
  )
) else (
  if exist ".venv" (
    echo Removing incomplete virtual environment from the previous setup attempt...
    rmdir /s /q ".venv"
  )
)

if not exist ".venv\Scripts\python.exe" (
  py -3.14 -m venv .venv
  if errorlevel 1 goto :error
)

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] The virtual environment was not created.
  goto :error
)

echo [3/4] Updating pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :error

echo [4/4] Installing project dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo.
echo [SUCCESS] Setup complete using:
".venv\Scripts\python.exe" --version
echo Run run_windows.bat to open Chess Ngu Lon.
pause
exit /b 0

:error
echo.
echo [ERROR] Setup failed. Keep this window open and send a screenshot of the error.
pause
exit /b 1
