@echo off
chcp 65001 >nul
rem Creates the standalone TRAINING copy next to this folder (the same folder name + "-Training"): a full separate copy of the
rem program with its own data and settings (port = system port + 1). The Windows setup wizard creates it automatically.
rem Updating the system from Settings (or UPDATE-Windows.bat) can update the training copy with the same file.
cd /d "%~dp0"
for %%I in ("%~dp0.") do set "DST=%%~fI-Training"
set "PORT=8080"
for /f "tokens=1,2 delims== " %%a in ('findstr /r /b /i /c:"port *=" config.ini 2^>nul') do set "PORT=%%b"
set /a TPORT=PORT+1
if exist "%DST%\config.ini" (
  echo.
  echo   The training copy already exists:  %DST%
  echo   It is updated together with the system (Settings ^> System update, or UPDATE-Windows.bat).
  echo.
  pause
  exit /b 0
)
robocopy "%~dp0." "%DST%" /E /XD data _previous _update_tmp __pycache__ /XF config.ini install-info.txt /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo   Copy failed.
  pause
  exit /b 1
)
(
echo ; Warehouse Management System - TRAINING COPY
echo [server]
echo port = %TPORT%
echo host = 0.0.0.0
echo open_browser = yes
echo mode = training
echo data_dir =
) > "%DST%\config.ini"
echo.
echo   Training copy created:  %DST%
echo   1^) Run START-Windows.bat inside it. The first-time setup loads the demo data and the training accounts.
echo   2^) Other devices open:  http://THIS-COMPUTER-IP:%TPORT%   (run firewall-allow-LAN.bat in the copy as administrator)
echo.
pause
