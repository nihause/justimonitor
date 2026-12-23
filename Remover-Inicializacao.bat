@echo off
REM Remove o JustiMonitor da inicializacao do Windows (usuario atual) e
REM encerra o processo, se estiver rodando.

setlocal
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$p = Join-Path $ws.SpecialFolders('Startup') 'JustiMonitor.lnk';" ^
  "if (Test-Path $p) { Remove-Item $p -Force; 'Atalho de inicializacao removido.' } else { 'Nao havia atalho de inicializacao.' }"

taskkill /im JustiMonitor.exe /f >nul 2>&1
if errorlevel 1 (
  echo  JustiMonitor nao estava em execucao.
) else (
  echo  JustiMonitor encerrado.
)
echo.
pause
endlocal
