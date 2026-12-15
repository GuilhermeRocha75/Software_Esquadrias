@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\instalar_software.ps1"
if errorlevel 1 (
  echo Instalacao interrompida. Confira a mensagem acima e execute novamente.
  pause
  exit /b 1
)
