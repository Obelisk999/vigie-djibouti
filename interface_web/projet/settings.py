"""Réglages de l'interface de suivi de l'agent : sur le poste local, ou en version de démonstration hébergée (Render)."""

import os
from pathlib import Path

from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent   # interface_web/
AGENT_DIR = BASE_DIR.parent                          # agent_djibouti/ (code de l'agent)
RAPPORTS_DIR = Path(os.environ.get("AGENT_RAPPORTS_DIR", AGENT_DIR / "rapports"))  # un dossier par exécution

# Version en ligne : Render définit RENDER. On y consulte les analyses déjà faites, sans en lancer de nouvelles.
EN_LIGNE = "RENDER" in os.environ or os.environ.get("VIGIE_EN_LIGNE") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or get_random_secret_key()
DEBUG = not EN_LIGNE
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
if HOTE := os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(HOTE)
    CSRF_TRUSTED_ORIGINS = [f"https://{HOTE}"]
# En ligne, lancer une analyse demande ce code, choisi par le propriétaire dans Render : sans lui, pas d'analyse
# Les comptes (suivi/comptes.py) : variable VIGIE_COMPTES en ligne, fichier comptes.txt sur le PC (jamais envoyé sur GitHub)
_FICHIER_COMPTES = AGENT_DIR / "comptes.txt"
COMPTES_TEXTE = os.environ.get("VIGIE_COMPTES") or (_FICHIER_COMPTES.read_text(encoding="utf-8") if _FICHIER_COMPTES.exists() else "")
# VIGIE_PRIVE=1 : les visiteurs sans compte ne voient plus rien (par défaut, la lecture reste ouverte)
# Site réservé aux comptes : la page de connexion vient avant tout le reste. VIGIE_PUBLIC=1 rouvrirait la lecture aux visiteurs.
TELECHARGEMENT_DIR = BASE_DIR / "telechargement"   # l'APK publié et sa version (publier_apk.py)
LECTURE_PUBLIQUE = os.environ.get("VIGIE_PUBLIC") == "1"
# Les modèles locaux en ligne : l'Ollama du PC du projet, joint par le tunnel (tunnel_ollama.py)
OLLAMA_DISTANT = bool(os.environ.get("OLLAMA_URL"))

INSTALLED_APPS = ["django.contrib.staticfiles", "suivi"]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "suivi.comptes.Intendant",
]

ROOT_URLCONF = "projet.urls"
WSGI_APPLICATION = "projet.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request", "suivi.contexte.en_ligne", "suivi.contexte.compte", "suivi.contexte.navigation"]},
    }
]

# Pas de base de données : les exécutions sont lues directement dans rapports/
DATABASES = {}

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"   # rempli par collectstatic, pour la version en ligne

if EN_LIGNE:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")   # sert les fichiers statiques
    STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"}}
    LOGGING = {"version": 1, "disable_existing_loggers": False,
               "handlers": {"console": {"class": "logging.StreamHandler"}},
               "loggers": {"django": {"handlers": ["console"], "level": "WARNING"}}}

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
