@echo off
setlocal
cd /d "%~dp0"

echo [1/4] Installing/checking Python 3.14 with the Python Install Manager...
where pymanager >nul 2>&1
if errorlevel 1 goto :legacy_manager

pymanager install 3.14
if errorlevel 1 goto :python_install_failed
goto :python_ready

:legacy_manager
echo The pymanager command is not on PATH. Trying py install...
py install 3.14
if errorlevel 1 goto :python_install_failed

:python_ready
echo.
echo [2/4] Creating the project's virtual environment with Python 3.14...

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>&1
  if errorlevel 1 (
    echo Existing .venv uses a different Python version. Recreating it...
    rmdir /s /q ".venv"
  )
) else (
  if exist ".venv" (
    echo Removing incomplete virtual environment from the previous setup attempt...
    rmdir /s /q ".venv"
  )
)

if exist ".venv" goto :create_failed

where pymanager >nul 2>&1
if errorlevel 1 (
  py -3.14 -m venv .venv
) else (
  pymanager exec -V:3.14 -I -m venv .venv
)
if errorlevel 1 goto :create_failed

if not exist ".venv\Scripts\python.exe" goto :create_failed
".venv\Scripts\python.exe" -c "import sys; print(sys.version); print(sys.executable)"
if errorlevel 1 goto :create_failed

echo.
echo [3/4] Updating pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :error

echo.
echo [4/4] Installing project dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo.
echo [SUCCESS] Setup complete using:
".venv\Scripts\python.exe" --version
echo Run run_windows.bat to open Chess Ngu Lon.
pause
exit /b 0

:python_install_failed
echo.
echo [ERROR] Could not install Python 3.14.
echo Keep Python 3.15 installed. Check that Python Install Manager is installed,
echo then run "pymanager install 3.14" in Command Prompt.
echo.
pause
exit /b 1

:create_failed
echo.
echo [ERROR] Could not create the Python 3.14 virtual environment.
echo The install manager should now have Python 3.14 installed.
echo Check it with "pymanager list" and try setup_windows.bat again.
echo.
pause
exit /b 1

:error
echo.
echo [ERROR] Dependency installation failed. Keep this window open and send a screenshot.
pause
exit /b 1
