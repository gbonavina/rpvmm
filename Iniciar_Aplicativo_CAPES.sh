#!/usr/bin/env bash

# PPG-PO CAPES - Coletor Bibliometrico e Otimizador
cd "$(dirname "$0")" || exit 1

echo "=============================================================="
echo "  Iniciando Aplicativo Desktop PPG-PO CAPES (UNIFESP / ITA)"
echo "=============================================================="

# Detecta o interpretador Python disponivel
if command -v python3.11 >/dev/null 2>&1; then
    PY_CMD="python3.11"
elif command -v python3 >/dev/null 2>&1; then
    PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PY_CMD="python"
else
    echo "[ERRO] Python nao encontrado no sistema! Instale o Python 3.10+ em python.org."
    read -rp "Pressione Enter para sair..."
    exit 1
fi

# Verifica dependencias e instala se necessario
if ! $PY_CMD -c "import customtkinter, pandas, openpyxl, requests, bs4, pulp, selenium" >/dev/null 2>&1; then
    echo "Instalando dependencias necessarias pela primeira vez..."
    $PY_CMD -m pip install -r requirements_app.txt
fi

echo "Abrindo interface grafica..."
if ! $PY_CMD aplicativo_capes.py; then
    echo
    echo "[ERRO] O aplicativo encerrou com erro. Verifique as mensagens acima."
    read -rp "Pressione Enter para sair..."
fi
