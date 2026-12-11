@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "TARGET=%~dp0START-Windows.bat"
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ARKAN Warehouse System.lnk"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); $s.TargetPath=$env:TARGET; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
if exist "%LNK%" (
  echo.
  echo   Done. The system will start automatically when you sign in to Windows.
  echo   To stop auto-start, delete the shortcut "ARKAN Warehouse System" from the Startup folder:
  echo   %APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
) else (
  echo   Could not create the startup shortcut.
)
echo.
pause
