@echo off
rem Créer, changer ou supprimer les comptes du site et de l application (comptes.py)
cd /d "%~dp0"
chcp 65001 >nul
".venv\Scripts\python.exe" comptes.py
pause
