@echo off
chcp 65001 >nul
rem Creates the standalone TRAINING copy next to this folder: same program, its own data and settings (port 8081).
cd /d "%~dp0"
set "DST=%~dp0..\ArkanWarehouse-Training"
if exist "%DST%\config.ini" (
  echo.
  echo   The training copy already exists:  %DST%
  echo   To update it, upload the same signed update from its own Settings page.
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
echo port = 8081
echo host = 0.0.0.0
echo open_browser = yes
echo mode = training
echo data_dir =
) > "%DST%\config.ini"
echo.
echo   Training copy created:  %DST%
echo   1^) Run START-Windows.bat inside it. The first-time setup loads the demo data and the training accounts.
echo   2^) Other devices open:  http://THIS-COMPUTER-IP:8081   (run firewall-allow-LAN.bat in the copy as administrator)
echo.
pause
