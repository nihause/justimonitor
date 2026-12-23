@echo off
REM Instala o JustiMonitor para iniciar junto com o Windows (usuario atual).
REM Cria um atalho do JustiMonitor.exe na pasta de Inicializacao.
REM Coloque este .bat na MESMA pasta do JustiMonitor.exe.

setlocal
set "EXE=%~dp0JustiMonitor.exe"

if not exist "%EXE%" (
  echo.
  echo  ERRO: JustiMonitor.exe nao encontrado nesta pasta:
  echo    %~dp0
  echo  Copie o .bat para a mesma pasta do executavel.
  echo.
  pause
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$lnk = $ws.CreateShortcut((Join-Path $ws.SpecialFolders('Startup') 'JustiMonitor.lnk'));" ^
  "$lnk.TargetPath = '%EXE%';" ^
  "$lnk.WorkingDirectory = '%~dp0';" ^
  "$lnk.Description = 'JustiMonitor - monitoramento transparente';" ^
  "$lnk.Save()"

if errorlevel 1 (
  echo  Falha ao criar o atalho de inicializacao.
  pause
  exit /b 1
)

echo.
echo  JustiMonitor instalado na inicializacao do Windows.
echo  Ele vai subir sozinho no proximo logon. Iniciando agora...
start "" "%EXE%"
echo.
timeout /t 3 >nul
endlocal
