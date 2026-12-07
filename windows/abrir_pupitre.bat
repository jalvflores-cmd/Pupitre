@echo off
rem Abre Pupitre en el navegador, en el puerto que este usando (8080 o el que eligio al iniciar).
call "%~dp0_comun.bat"
start "" http://localhost:%PUERTO%/
