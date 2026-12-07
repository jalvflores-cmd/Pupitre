@echo off
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
schtasks /end /tn "Pupitre" >nul 2>&1
timeout /t 3 /nobreak >nul
schtasks /run /tn "Pupitre"
timeout /t 10 /nobreak >nul
call "%~dp0_comun.bat"
echo Pupitre reiniciado. Abra http://localhost:%PUERTO%
echo Desde los demas computadores: http://%COMPUTERNAME%:%PUERTO%
pause
