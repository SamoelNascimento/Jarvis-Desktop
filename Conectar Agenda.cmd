@echo off
rem Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
if not defined OPENJARVIS_HOME set "OPENJARVIS_HOME=%LOCALAPPDATA%\Jarvis\config"
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" "%~dp0Conectar Agenda.py"

