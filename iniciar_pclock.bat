@echo off
chcp 65001 >nul
title PClock Holmes — Assistente Local de Hardware
cd /d "%~dp0"

echo ============================================================
echo   PClock Holmes — Inicializacao Automatica Local
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Criando ambiente virtual Python (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo Erro: Python 3.10+ nao encontrado no PATH. Instale em https://www.python.org/
        pause
        exit /b 1
    )
    echo [2/3] Instalando dependencias de requisitos.txt...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requisitos.txt
) else (
    echo [1/2] Ambiente virtual .venv encontrado.
)

echo [OK] Abrindo http://127.0.0.1:5000 no navegador...
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:5000"

echo [OK] Iniciando PClock Holmes com os modelos treinados locais...
".venv\Scripts\python.exe" servidor.py
pause
