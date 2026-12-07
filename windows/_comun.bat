@echo off
rem Variables comunes para los scripts de Pupitre (no ejecutar directamente).
set "PUPITRE_DIR=%~dp0.."
for %%I in ("%PUPITRE_DIR%") do set "PUPITRE_DIR=%%~fI"
set "PUPITRE_LOCAL=true"
set "PY=%PUPITRE_DIR%\.venv\Scripts\python.exe"
set "PYTHONUTF8=1"
rem Instalable de una sola herramienta: herramientas.txt con el codigo (libro, notas, convivencia, pie, utp, directiva)
if exist "%PUPITRE_DIR%\herramientas.txt" set /p PUPITRE_HERRAMIENTAS=<"%PUPITRE_DIR%\herramientas.txt"
rem Puerto en que atiende Pupitre (lo elige servidor_local.py: 8080 o el primero libre)
set "PUERTO=8080"
if exist "%PUPITRE_DIR%\datos\puerto.txt" set /p PUERTO=<"%PUPITRE_DIR%\datos\puerto.txt"
chcp 65001 >nul
