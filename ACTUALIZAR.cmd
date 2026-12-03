@echo off
rem Actualiza el banco a la ultima version del repositorio de GitHub. No toca .env ni las grabaciones.
chcp 65001 >nul
title Banco remoto CFW500 - actualizar
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0actualizar.ps1" %*
echo.
pause
