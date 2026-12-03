@echo off
rem Arranca el banco remoto (pagina sin login). Doble clic. La primera vez instala lo necesario.
chcp 65001 >nul
title Banco remoto CFW500
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Creando el entorno de Python, la primera vez tarda unos minutos...
  py -3 -m venv .venv || python -m venv .venv
  .venv\Scripts\python.exe -m pip install -r requirements.txt
)
if not exist .env copy .env.example .env >nul
echo Abrir http://localhost:8200 en el navegador. Para apagar: cerrar esta ventana.
.venv\Scripts\python.exe -m app
pause
