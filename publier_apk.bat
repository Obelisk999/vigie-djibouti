@echo off
rem Publier une nouvelle version de l application Android (publier_apk.py)
cd /d "%~dp0"
chcp 65001 >nul
set /p NOTES="Qu est-ce qui change dans cette version ? "
set /p ENVOI="Envoyer sur le site en ligne apres la compilation ? (o/n) "
if /i "%ENVOI%"=="o" (
  ".venv\Scripts\python.exe" publier_apk.py --notes "%NOTES%" --envoyer
) else (
  ".venv\Scripts\python.exe" publier_apk.py --notes "%NOTES%"
)
pause
