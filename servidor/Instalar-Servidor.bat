@echo off
REM Duplo clique: pede permissao de administrador e prepara o servidor.
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar-servidor.ps1"
echo.
pause
