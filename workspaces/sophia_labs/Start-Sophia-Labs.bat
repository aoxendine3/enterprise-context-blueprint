@echo off
rem Sophia-Labs launcher for Windows. Double-click to start.
rem First run sets up a private Python environment in .venv (a few minutes, once).
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo Sophia-Labs needs Python 3.10 or newer.
  echo We are opening the download page. Install it, tick "Add python.exe to PATH", then double-click this file again.
  start "" "https://www.python.org/downloads/windows/"
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up Sophia-Labs. This takes a few minutes, once...
  %PY% -m venv .venv || (echo Could not create the Python environment. & pause & exit /b 1)
)
set "VPY=.venv\Scripts\python.exe"
fc /b requirements.txt .venv\installed-core.txt >nul 2>nul
if errorlevel 1 (
  "%VPY%" -m pip install --quiet --upgrade pip >nul 2>nul
  "%VPY%" -m pip install --quiet -r requirements.txt || (echo Installing failed. Check your internet connection and try again. & pause & exit /b 1)
  copy /y requirements.txt .venv\installed-core.txt >nul
)
fc /b requirements-voice.txt .venv\installed-voice.txt >nul 2>nul
if errorlevel 1 (
  "%VPY%" -m pip install --quiet -r requirements-voice.txt >nul 2>nul || echo The natural voice could not be installed; your browser's voice will be used.
  copy /y requirements-voice.txt .venv\installed-voice.txt >nul
)
"%VPY%" -m sophia_labs %*
if errorlevel 1 pause
