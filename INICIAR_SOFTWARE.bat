@echo off
setlocal
set "PROJECT_ROOT=%~dp0"
if not defined DATABASE_URL (
  set "LAUNCHER=iniciar_teste_banco.ps1"
) else (
  set "LAUNCHER=iniciar_software.ps1"
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%PROJECT_ROOT%tools\%LAUNCHER%"
if errorlevel 1 (
  echo.
  echo Falha ao iniciar o Software Esquadrias. Leia a mensagem acima.
  pause
  exit /b 1
)
exit /b 0
