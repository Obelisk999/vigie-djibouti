# Lance l'interface web de l'agent.
# Par défaut, le modèle local (Ollama) suffit : aucune clé n'est demandée.
# Les clés Gemini ou Claude, facultatives, sont saisies masquées et gardées uniquement pour cette
# fenêtre : elles ne sont écrites dans aucun fichier.
$ErrorActionPreference = "Stop"
Set-Location -Path (Join-Path $PSScriptRoot "interface_web")

function Lire-Cle([string]$invite) {
    $saisie = Read-Host $invite -AsSecureString
    return [System.Net.NetworkCredential]::new("", $saisie).Password
}

# Ouvre Ollama s'il ne tourne pas déjà
try {
    Invoke-WebRequest -Uri "http://127.0.0.1:11434/api/version" -UseBasicParsing -TimeoutSec 3 | Out-Null
} catch {
    $ollama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama app.exe"
    if (Test-Path $ollama) {
        Write-Host "Ouverture d'Ollama..."
        Start-Process -FilePath $ollama
    } else {
        Write-Host "Ollama n'est pas installé : le modèle local ne sera pas disponible (https://ollama.com)."
    }
}

if ((Read-Host "Entrée pour démarrer, ou c puis Entrée pour saisir une clé Gemini ou Claude") -eq "c") {
    $cle = Lire-Cle "Clé Gemini (Google AI Studio), ou Entrée pour passer"
    if ($cle) { $env:GEMINI_API_KEY = $cle }
    $cle = Lire-Cle "Clé Anthropic, ou Entrée pour passer"
    if ($cle) { $env:ANTHROPIC_API_KEY = $cle }
}

Write-Host ""
Write-Host "Interface : http://127.0.0.1:8000/   (Ctrl+C pour arrêter)"
# Ouvre le navigateur quand le serveur a eu le temps de démarrer
Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile -Command "Start-Sleep 5; Start-Process http://127.0.0.1:8000/"'

& (Join-Path $PSScriptRoot ".venv\Scripts\python.exe") manage.py runserver
