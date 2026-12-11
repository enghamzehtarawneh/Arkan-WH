@echo off
chcp 65001 >nul
title ARKAN - Warehouse Management System
cd /d "%~dp0"
set "PY="
if exist "%~dp0python\python.exe" set "PY="%~dp0python\python.exe""
if not defined PY where py >nul 2>&1 && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  where python >nul 2>&1 && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo   Python 3.8 or newer is required and was not found on this computer.
  echo   1^) Download it free from:  https://www.python.org/downloads/
  echo   2^) During installation tick:  "Add python.exe to PATH"
  echo   3^) Run START-Windows.bat again.
  echo.
  pause
  exit /b 1
)
%PY% server.py %*
echo.
echo   The system has stopped. Press any key to close this window.
pause >nul
