@echo off
setlocal
cd /d "%~dp0"
call "Iniciar Jarvis.cmd" --setup --no-start
if errorlevel 1 exit /b 1
echo Se o Jarvis estiver aberto, encerre e abra novamente para aplicar as mudancas.
pause
