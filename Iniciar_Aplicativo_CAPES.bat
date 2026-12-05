@echo off
chcp 65001 >nul
title PPG-PO CAPES - Coletor Bibliometrico e Otimizador
cd /d "%~dp0"

echo ==============================================================
echo   Iniciando Aplicativo Desktop PPG-PO CAPES (UNIFESP / ITA)
echo ==============================================================

rem Procura um Python 3.10+ que realmente execute (evita o atalho vazio da Microsoft Store).
set "PY_CMD="
for %%C in ("python" "py -3" "python3" "python3.12" "python3.11") do (
    if not defined PY_CMD (
        %%~C -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY_CMD=%%~C"
    )
)

if not defined PY_CMD goto :sem_python

echo Python encontrado: %PY_CMD%
%PY_CMD% -c "import customtkinter, pandas, openpyxl, requests, bs4, pulp, selenium, scipy" >nul 2>&1
if errorlevel 1 goto :instalar
goto :abrir

:instalar
echo Instalando dependencias necessarias pela primeira vez...
%PY_CMD% -m pip install -r requirements_app.txt
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao instalar as dependencias. Verifique a conexao e as mensagens acima.
    pause
    exit /b 1
)

:abrir
echo Abrindo interface grafica...
%PY_CMD% aplicativo_capes.py
if errorlevel 1 (
    echo.
    echo [ERRO] O aplicativo encerrou com erro. Verifique as mensagens acima.
    pause
)
exit /b 0

:sem_python
echo [ERRO] Python 3.10+ nao encontrado no sistema! Instale o Python em python.org
echo        e marque a opcao "Add python.exe to PATH" durante a instalacao.
pause
exit /b 1
