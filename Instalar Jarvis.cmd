@echo off
setlocal
title Jarvis - Instalacao
cd /d "%~dp0"
echo.
echo     J A R V I S    /    Assistente pessoal
echo.
echo Esta instalacao usa a pasta atual e preserva seus dados pessoais.
echo Se faltarem uv, Node.js ou Ollama, o Windows podera pedir confirmacao.
echo.
where uv.exe >nul 2>nul
if errorlevel 1 (
    if /i "%~1"=="--preparar" goto missing
    echo Instalando o gerenciador Python uv...
    winget install --id astral-sh.uv --exact --source winget
    if errorlevel 1 goto missing
    set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%USERPROFILE%\.local\bin;%PATH%"
)
where uv.exe >nul 2>nul
if errorlevel 1 goto missing
uv run --no-project --python 3.12 scripts\instalar_jarvis.py %*
if errorlevel 1 goto fail
if /i "%~1"=="--preparar" exit /b 0
call "Iniciar Jarvis.cmd"
exit /b %errorlevel%

:missing
echo Instale o uv em https://docs.astral.sh/uv/ e abra este arquivo novamente.
:fail
echo A instalacao nao foi concluida. Confira a mensagem acima.
if /i not "%~1"=="--preparar" pause
exit /b 1
