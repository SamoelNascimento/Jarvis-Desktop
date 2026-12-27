@echo off
rem Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
setlocal
if not defined OPENJARVIS_HOME set "OPENJARVIS_HOME=%LOCALAPPDATA%\Jarvis\config"
set "OPENJARVIS_CONFIG=%OPENJARVIS_HOME%\config.toml"
if not defined ULTRON_VOICE set "ULTRON_VOICE=pt-BR-AntonioNeural"
if not defined ULTRON_STT_LANGUAGE set "ULTRON_STT_LANGUAGE=pt"
if not defined ULTRON_REPLY_LANGUAGE set "ULTRON_REPLY_LANGUAGE=Portuguese (Brazil)"
if not defined ULTRON_DESKTOP_STT set "ULTRON_DESKTOP_STT=base"
set "ULTRON_UI_MODE=production"
set "ULTRON_MINIMAL_SERVE_BOOTSTRAP=1"
set "ULTRON_LAZY_SPEECH=1"
set "ULTRON_PRELOAD_VISION=0"
set "ULTRON_PRELOAD_SERVER_VOICE=0"
set "ULTRON_STATIC_CACHE=1"
set "ULTRON_DEFER_DESKTOP_STT=1"
title Jarvis
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto install
if not exist "src\ultron\server\static\index.html" goto install
".venv\Scripts\python.exe" -m ultron.launcher %*
if errorlevel 1 (
  echo Falha na inicializacao do Jarvis.
  pause
  exit /b 1
)
exit /b 0

:install
echo Para concluir a instalacao, abra "Instalar Jarvis.cmd" nesta pasta.
pause
exit /b 1
