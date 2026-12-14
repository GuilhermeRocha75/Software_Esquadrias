@echo off
setlocal
set "ESQUADRIAS_PG_PORT=5042"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\iniciar_teste_banco.ps1"
if errorlevel 1 pause
