@echo off
title 🚀 Vegas Finance - Inicializando...

REM Caminho da pasta do projeto
cd /d "A:\DESENVOLVIMENTO\FINANCAS_VEGAS\vegas_finance_v3"

REM Caminho do Python no ambiente virtual
set PYTHON_PATH="A:\DESENVOLVIMENTO\FINANCAS_VEGAS\vegas_finance_v3\.venv\Scripts\python.exe"

echo [1/3] Iniciando servidor Streamlit...
start "" %PYTHON_PATH% -m streamlit run app.py --server.headless true --server.port 8501 --server.address localhost --browser.gatherUsageStats false

echo [2/3] Aguardando inicialização do servidor...
timeout /t 5 >nul

echo [3/3] Abrindo Vegas Finance no navegador Chrome...
start "" "chrome.exe" "http://localhost:8501"

exit
