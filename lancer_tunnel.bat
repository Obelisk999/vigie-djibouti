@echo off
rem Double-cliquer pour relier le site en ligne aux modeles locaux de ce PC (Ollama).
"%~dp0.venv\Scripts\python.exe" "%~dp0tunnel_ollama.py"
pause
