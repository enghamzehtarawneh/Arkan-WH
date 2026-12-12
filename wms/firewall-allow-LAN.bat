@echo off
chcp 65001 >nul
cd /d "%~dp0"
net session >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Right-click this file and choose "Run as administrator".
  echo.
  pause
  exit /b 1
)
set "PORT=8080"
for /f "tokens=1,2 delims== " %%a in ('findstr /r /b /i /c:"port *=" config.ini 2^>nul') do set "PORT=%%b"
set "RULE=ARKAN Warehouse System"
findstr /r /b /i /c:"mode *= *training" config.ini >nul 2>&1 && set "RULE=ARKAN Warehouse System - Training"
netsh advfirewall firewall delete rule name="%RULE%" >nul 2>&1
netsh advfirewall firewall add rule name="%RULE%" dir=in action=allow protocol=TCP localport=%PORT% remoteip=LocalSubnet profile=any
if errorlevel 1 (
  echo   Could not add the firewall rule.
) else (
  echo.
  echo   Done. Devices on the SAME local network can now open the system on port %PORT%.
  echo   The rule allows the local network only - it does not open the system to the internet.
)
echo.
pause
