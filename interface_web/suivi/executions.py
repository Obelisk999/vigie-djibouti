"""Accès aux exécutions de l'agent : un dossier par exécution dans rapports/, lu tel quel.

L'agent (main.py) écrit au fil de l'eau progression.json, articles.json, evenements.json,
scores.json, trace.jsonl (un appel au modèle par ligne) puis etat.json et rapport.html.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.http import Http404


def _charger_config_agent():
    """Charge agent_djibouti/config.py sans l'ajouter au chemin d'import de Django."""
    spec = importlib.util.spec_from_file_location("config_agent", settings.AGENT_DIR / "config.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AGENT = _charger_config_agent()
AGENT_DIR = settings.AGENT_DIR

ID_VALIDE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4,6}$")
ETAPES_DEFAUT = [
    "Collecte des articles",
    "Regroupement en événements (LLM)",
    "Vérification : règle des sources",
    "Score de risque",
    "Synthèse et rapport",
]
DELAI_SANS_NOUVELLES = timedelta(minutes=20)

_processus: dict[str, subprocess.Popen] = {}  # exécutions lancées depuis l'interface


# --- Lecture des fichiers ------------------------------------------------------

def _lire_json(chemin: Path, defaut=None):
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return defaut


def _lire_trace(chemin: Path) -> list[dict]:
    appels = []
    try:
        for ligne in chemin.read_text(encoding="utf-8").splitlines():
            try:
                appels.append(json.loads(ligne))
            except json.JSONDecodeError:
                pass  # ligne en cours d'écriture
    except FileNotFoundError:
        pass
    return appels


def dossier(ident: str) -> Path:
    if not ID_VALIDE.match(ident):
        raise Http404("Identifiant d'exécution invalide")
    d = settings.RAPPORTS_DIR / ident
    if not d.is_dir():
        raise Http404("Exécution introuvable")
    return d


def date_affichee(ident: str) -> str:
    jour, heure = ident.split("_")
    a, m, j = jour.split("-")
    return f"{j}/{m}/{a} {heure[:2]}:{heure[2:4]} UTC"


def etat_final(d: Path) -> dict:
    return _lire_json(d / "etat.json", {})


def lire_validation(ident: str) -> dict:
    """Ce qu'un humain a décidé sur cette analyse (voir moteur.py)."""
    return {"decisions": {}, "journal": [], **_lire_json(dossier(ident) / "validation.json", {})}


def scores(ident: str) -> dict | None:
    d = dossier(ident)
    v = lire_validation(ident)
    if v.get("signature") and v.get("scores"):     # une analyse signée affiche le niveau validé par l'humain
        return v["scores"]
    return etat_final(d).get("scores") or _lire_json(d / "scores.json")


def _insecable(texte: str) -> str:
    return re.sub(r" ([:;?!»%])", "\u00a0\\1", texte).replace("« ", "«\u00a0")


def evenements(d: Path) -> list[dict]:
    evs = etat_final(d).get("evenements") or _lire_json(d / "evenements.json", [])
    for ev in evs:
        ev["titre_brut"] = ev.get("titre", "")     # le texte exact, clé des empreintes enregistrées
        ev["titre"] = _insecable(ev["titre_brut"])
    return evs


# --- État d'une exécution --------------------------------------------------------

def _processus_actif(ident: str) -> bool | None:
    """True / False si lancé depuis l'interface, None si on ne le connaît pas."""
    p = _processus.get(ident)
    return None if p is None else p.poll() is None


def execution_en_cours() -> str | None:
    for ident, p in _processus.items():
        if p.poll() is None:
            return ident
    return None


def progression(ident: str) -> dict:
    d = dossier(ident)
    base = {"etape": 0, "total": len(ETAPES_DEFAUT), "libelle": "", "message": "", "etapes": ETAPES_DEFAUT,
            "options": {}}
    prog = _lire_json(d / "progression.json")
    if prog is None:  # exécution ancienne, ou tout juste lancée
        if _processus_actif(ident):
            return {**base, "etat": "en_cours", "libelle": "Démarrage"}
        if (d / "etat.json").exists():
            return {**base, "etat": "termine", "etape": 5}
        if (d / "articles.json").exists():
            return {**base, "etat": "termine", "etape": 1, "message": "Collecte seule",
                    "options": {"collecte_seule": True}}
        return {**base, "etat": "erreur", "message": "Aucune donnée dans ce dossier."}

    prog = {**base, **prog}
    if prog["etat"] == "en_cours":
        actif = _processus_actif(ident)
        if actif is False:  # le processus est fini : on relit son dernier état
            prog = {**base, **_lire_json(d / "progression.json", prog)}
            if prog["etat"] == "en_cours":
                prog.update(etat="interrompu", message="Le processus s'est arrêté sans terminer.")
        elif actif is None:  # lancé en ligne de commande, ou serveur redémarré
            maj = datetime.fromisoformat(prog["maj"])
            if datetime.now(timezone.utc) - maj > DELAI_SANS_NOUVELLES:
                prog.update(etat="interrompu", message="Aucune nouvelle depuis plus de 20 minutes.")
    return prog


def journal(ident: str, dernieres_lignes: int | None = None) -> str:
    try:
        texte = (dossier(ident) / "journal.log").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""
    if dernieres_lignes:
        texte = "\n".join(texte.splitlines()[-dernieres_lignes:])
    return re.sub(r"[A-Za-z]:\\Users\\[^\\\r\n]+\\", r"~\\", texte)   # sans le nom du compte Windows


def compteurs(ident: str) -> dict:
    d = dossier(ident)
    return {
        "nb_articles": len(_lire_json(d / "articles.json", [])),
        "nb_evenements": len(evenements(d)),
        "nb_appels": len(_lire_trace(d / "trace.jsonl")),
    }


def resume(ident: str) -> dict:
    prog = progression(ident)
    sc = scores(ident)
    return {
        "id": ident,
        "date": date_affichee(ident),
        "etat": prog["etat"],
        "etape": prog["etape"],
        "libelle": prog.get("libelle", ""),
        "message": prog.get("message", ""),
        "collecte_seule": prog.get("options", {}).get("collecte_seule", False),
        "niveau": sc.get("niveau") if sc else None,
        "score": sc.get("global") if sc else None,
        # Score à lire avec prudence : exécution coupée, ou lots d'articles non lus par le modèle
        "incomplet": bool(sc) and (prog["etat"] != "termine" or bool(prog.get("avertissements"))),
        "fournisseur": prog.get("options", {}).get("fournisseur", ""),
        **compteurs(ident),
    }


def lister() -> list[dict]:
    if not settings.RAPPORTS_DIR.is_dir():
        return []
    return [
        resume(d.name)
        for d in sorted(settings.RAPPORTS_DIR.iterdir(), reverse=True)
        if d.is_dir() and ID_VALIDE.match(d.name)
    ]


def detail(ident: str) -> dict:
    d = dossier(ident)
    final = etat_final(d)
    return {
        "articles": _lire_json(d / "articles.json", []),
        "evenements": evenements(d),
        "scores": scores(ident),
        "synthese": final.get("synthese"),
        "meta": final.get("meta", {}),
        "trafic": _lire_json(d / "portwatch.json"),
        "capteurs": _lire_json(d / "capteurs.json"),
        "souvenirs": _lire_json(d / "souvenirs.json", []),
        "validation": lire_validation(ident),
        "trace": _lire_trace(d / "trace.jsonl"),
        "journal": journal(ident),
        "rapport_html": (d / "rapport.html").exists(),
    }


def nb_medias(ident: str) -> int:
    articles = _lire_json(dossier(ident) / "articles.json", [])
    return len({a["domaine"] for a in articles if a["domaine"] not in AGENT.AGREGATEURS})


def historique() -> list[dict]:
    fichier = settings.RAPPORTS_DIR / "historique.csv"
    if not fichier.exists():
        return []
    with fichier.open(encoding="utf-8") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    return [
        {"date": l["date"], "score": float(l["score_global"]), "niveau": l["niveau"]}
        for l in lignes if l.get("score_global")
    ]


# --- Lancement ----------------------------------------------------------------

def cles_disponibles() -> dict:
    """Clés présentes dans l'environnement du serveur (transmises à l'agent qu'il lance)."""
    return {
        "gemini": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "claude": bool(os.environ.get("ANTHROPIC_API_KEY")),
    }


def navires_au_port() -> dict:
    """Les navires au port en ce moment (agent_djibouti/navires.py), relevés toutes les 15 minutes au plus."""
    spec = importlib.util.spec_from_file_location("navires_agent", settings.AGENT_DIR / "navires.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.presenter(module.charger(settings.RAPPORTS_DIR / "navires.json"))


def sante_ollama() -> dict:
    """Ollama répond-il, et le modèle du profil est-il installé ?"""
    modele = AGENT.MODELE_LOCAL or AGENT.profil_local()["modele"]
    hote = urlsplit(AGENT.OLLAMA_URL).hostname or "?"     # jamais le jeton
    try:
        r = requests.get(f"{AGENT.OLLAMA_URL}/api/tags", timeout=8)
        if r.status_code != 200:
            probleme = {401: "le tunnel refuse le jeton : recollez l'adresse affichée par lancer_tunnel.bat",
                        530: "le tunnel est fermé : relancez lancer_tunnel.bat"}.get(r.status_code, f"réponse {r.status_code} de {hote}")
            return {"ollama": False, "modele_installe": False, "modele": modele, "probleme": probleme}
        noms = [m["name"] for m in r.json().get("models", [])]
    except requests.exceptions.InvalidURL:
        return {"ollama": False, "modele_installe": False, "modele": modele, "probleme": "adresse OLLAMA_URL mal formée"}
    except requests.Timeout:
        return {"ollama": False, "modele_installe": False, "modele": modele, "probleme": f"{hote} ne répond pas à temps"}
    except (requests.RequestException, ValueError) as exc:
        return {"ollama": False, "modele_installe": False, "modele": modele, "probleme": f"{hote} injoignable ({type(exc).__name__})"}
    return {"ollama": True, "modele_installe": modele in noms or f"{modele}:latest" in noms, "modele": modele}


def arretable(ident: str) -> bool:
    return bool(_processus_actif(ident))


def arreter(ident: str) -> None:
    """Arrête une exécution lancée depuis cette interface (les autres ne lui appartiennent pas)."""
    if not arretable(ident):
        return
    _processus[ident].terminate()
    _processus[ident].wait(timeout=10)
    fichier = dossier(ident) / "progression.json"
    prog = _lire_json(fichier)
    if prog:
        prog.update(etat="interrompu", message="Arrêtée depuis l'interface.")
        fichier.write_text(json.dumps(prog, ensure_ascii=False, indent=1), encoding="utf-8")


def lancer(jours: int, min_sources: int, sans_gdelt: bool, sans_relance: bool, collecte_seule: bool,
           fournisseur: str) -> str:
    actif = execution_en_cours()
    if actif:
        raise RuntimeError(f"Une exécution est déjà en cours ({date_affichee(actif)}).")
    ident = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
    d = settings.RAPPORTS_DIR / ident
    d.mkdir(parents=True)

    cmd = [sys.executable, "-u", str(settings.AGENT_DIR / "main.py"), "--sortie", str(d),
           "--jours", str(jours), "--min-sources", str(min_sources)]
    if sans_gdelt:
        cmd.append("--sans-gdelt")
    if sans_relance:
        cmd.append("--sans-relance")
    if collecte_seule:
        cmd.append("--collecte-seule")
    if fournisseur in ("local", "gemini", "claude"):
        cmd += ["--fournisseur", fournisseur]

    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    with (d / "journal.log").open("w", encoding="utf-8") as log:
        _processus[ident] = subprocess.Popen(
            cmd, cwd=settings.AGENT_DIR, stdout=log, stderr=subprocess.STDOUT, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return ident
