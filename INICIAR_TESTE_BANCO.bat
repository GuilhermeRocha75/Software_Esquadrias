@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\iniciar_teste_banco.ps1"
if errorlevel 1 pause
