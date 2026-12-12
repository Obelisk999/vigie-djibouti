@echo off
rem Double-cliquer pour lancer l'interface web de l'agent.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0lancer_interface.ps1"
pause
