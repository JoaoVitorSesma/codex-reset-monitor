@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Configure o ambiente Python seguindo o README.md antes de abrir o painel.
    pause
    exit /b 1
)
echo Atualizando o uso local. Para consultar os anuncios publicos, use a opcao --refresh.
set "refresh="
if /i "%~1"=="--refresh" set "refresh=--refresh"
".venv\Scripts\python.exe" src\run_monitor.py --personal %refresh%
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "build\privado\uso.html"
