@echo off
rem ARKAN Warehouse System - one-click update.
rem Put the new version zip (ArkanWarehouse-vX.Y.Z.zip) in this folder (or keep it in Downloads), then run this file.
rem It runs from a temporary copy, so the update can safely replace this file.
if /i "%~1"=="__run" (
  set "APPDIR=%~2"
  goto run
)
rem Installed by the setup wizard (as a Windows service): updating needs administrator rights.
if exist "%~dp0python\python.exe" (
  net session >nul 2>&1 || (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
  )
)
set "APPDIR=%~dp0."
copy /y "%~f0" "%TEMP%\arkan-wms-update.bat" >nul 2>&1 || goto run
"%TEMP%\arkan-wms-update.bat" __run "%~dp0."
:run
chcp 65001 >nul
title ARKAN - Warehouse System Update
cd /d "%APPDIR%"
set "PY="
if exist "%APPDIR%\python\python.exe" set "PY="%APPDIR%\python\python.exe""
if not defined PY where py >nul 2>&1 && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  where python >nul 2>&1 && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo   Python 3.8 or newer was not found. Install it from https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)
%PY% updater.py
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  echo   Starting the system ...
  start "" "%APPDIR%\START-Windows.bat"
)
echo   Press any key to close this window.
pause >nul
exit /b %RC%
