"""Paramètres de l'agent : port suivi, requêtes, flux, catégories, pondérations et seuils."""

import os

PORT = "Port de Djibouti"

# --- Collecte -------------------------------------------------------------
JOURS = 7                 # fenêtre glissante, en jours
GDELT_ACTIF = True        # GDELT impose au moins 5 s entre deux requêtes
GDELT_PAUSE_S = 10
GDELT_TIMEOUT_S = 20
GDELT_REFUS_MAX = 1       # au-delà, on se passe de GDELT pour le reste de l'analyse
GDELT_MAX_PAR_REQUETE = 75

# Requêtes envoyées aux agrégateurs (Google News et GDELT)
REQUETES = {
    "fr": [
        "port de Djibouti",
        "Doraleh",
        "Djibouti Éthiopie corridor",
        "Bab el-Mandeb",
        "golfe d'Aden piraterie",
        "mer Rouge Houthis navires",
    ],
    "en": [
        "Port of Djibouti",
        "Doraleh port",
        "Djibouti Ethiopia corridor",
        "Bab el-Mandeb shipping",
        "Gulf of Aden piracy",
        "Red Sea Houthi shipping",
    ],
    # Les deux autres langues de la région. Google News n'a pas d'édition somalie : on cherche avec des mots somalis.
    "ar": [
        "ميناء جيبوتي",
        "جيبوتي إثيوبيا ميناء",
        "باب المندب سفن",
        "البحر الأحمر الحوثيون سفينة",
        "قراصنة خليج عدن",
    ],
    "so": [
        "Jabuuti dekedda",
        "Jabuuti Itoobiya dekad",
        "Badda Cas Xuutiyiinta",
        "Baab al-Mandab maraakiib",
        "burcad badeed markab",
    ],
}

NOMS_LANGUES = {"fr": "français", "en": "anglais", "ar": "arabe", "so": "somali"}

# Flux RSS directs (presse maritime et régionale), filtrés par MOTS_CLES
FLUX_RSS = {
    "gcaptain.com": "https://gcaptain.com/feed/",
    "maritime-executive.com": "https://maritime-executive.com/articles.rss",
    "splash247.com": "https://splash247.com/feed/",
    "hellenicshippingnews.com": "https://www.hellenicshippingnews.com/feed/",
    "allafrica.com": "https://allafrica.com/tools/headlines/rdf/djibouti/headlines.rdf",
    # Djibouti
    "lanation.dj": "https://www.lanation.dj/feed/",
    "rtd.dj": "https://www.rtd.dj/feed/",
    # En arabe
    "bbc.com": "https://feeds.bbci.co.uk/arabic/rss.xml",
    "skynewsarabia.com": "https://www.skynewsarabia.com/rss",
    "almasdaronline.com": "https://almasdaronline.com/rss",
    # En somali
    "bbc.com (somali)": "https://feeds.bbci.co.uk/somali/rss.xml",
    "caasimada.net": "https://www.caasimada.net/feed/",
    "horseedmedia.net": "https://horseedmedia.net/feed",
    "radiomuqdisho.so": "https://radiomuqdisho.so/feed/",
}

MOTS_CLES = [
    "djibouti", "doraleh", "tadjour", "bab el-mandeb", "bab al-mandab", "bab-el-mandeb",
    "red sea", "mer rouge", "gulf of aden", "golfe d'aden", "houthi", "somali", "pirat",
    "ethiopia", "éthiopie", "ethiopie", "eritrea", "érythrée", "erythree", "suez", "berbera",
    "جيبوتي", "باب المندب", "البحر الأحمر", "خليج عدن", "الحوثي", "قراصنة", "إثيوبيا", "قناة السويس", "ميناء",
    "jabuuti", "badda cas", "mandab", "xuuti", "burcad", "dekedda", "markab", "itoobiya",
]

# Agrégateurs et réseaux sociaux : ils relaient les autres, jamais comptés comme source
AGREGATEURS = {
    "google.com", "msn.com", "yahoo.com", "newsminimalist.com", "flipboard.com",
    "newsbreak.com", "ground.news", "wansom.ai", "inkl.com", "newsnow.co.uk",
    "facebook.com", "x.com", "twitter.com", "youtube.com", "linkedin.com",
    "instagram.com", "tiktok.com", "telegram.org", "t.me", "t.co", "reddit.com",
}

# Un même média publié sous plusieurs domaines : compté une seule fois
ALIAS_MEDIAS = {
    "energynow.ca": "energynow.com",
}

# --- Analyse LLM ----------------------------------------------------------
FOURNISSEUR = "local"     # "local" (Ollama, sans clé), "gemini" (GEMINI_API_KEY) ou "claude" (ANTHROPIC_API_KEY)

# Modèle local (Ollama). Pour passer du PC à un serveur GPU loué, deux lignes à changer :
#   PROFIL_LOCAL = "gpu"   et   OLLAMA_URL = "http://127.0.0.1:11435"  (tunnel SSH vers le serveur)
PROFIL_LOCAL = os.environ.get("PROFIL_LOCAL", "pc")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").strip().rstrip("/")   # tolère un espace ou un retour collé avec
OLLAMA_ESSAIS = 3         # Ollama plante parfois quand la mémoire manque : on réessaie avant de perdre un lot
OLLAMA_PAUSE_S = 15
MODELE_LOCAL = ""         # vide : le modèle du profil ; sinon force un modèle installé dans Ollama

PROFILS_LOCAUX = {
    # lot : nombre d'articles lus par appel (0 = tous d'un coup). Un petit modèle se perd au-delà d'une vingtaine.
    "pc": {"modele": "qwen3:4b-instruct", "num_ctx": 8192, "num_predict": 2600, "reflexion": False,
           "max_articles": 60, "lot": 20, "max_relances": 3, "max_candidats": 12,
           "num_thread": 4},  # mesuré sur ce PC : 3,3 mots par seconde avec 2, 5 avec 3, 7 avec 4
    "gpu": {"modele": "qwen3.8:27b", "num_ctx": 32768, "num_predict": 12000, "reflexion": False,
            "max_articles": 250, "lot": 0, "max_relances": 10, "max_candidats": 40},
}

# Mode « rapide » (par défaut sur ce PC) : le modèle de langue n'écrit que la synthèse, voir rapide.py.
# Mode « approfondi » : il lit et qualifie tous les articles ; compter plus de 30 minutes sans carte graphique.
MODE_LOCAL = "rapide" if PROFIL_LOCAL == "pc" else "approfondi"
MODELE_EMPREINTES = "embeddinggemma:300m-qat-q8_0"
SEUIL_EMPREINTES = 0.43      # ressemblance minimale entre deux titres pour parler du même fait
ECART_SUJETS = 0.10          # retiré à la ressemblance quand les deux titres ne relèvent pas du même domaine
SEUIL_MOTS = 0.34         # idem quand le modèle d'empreintes manque
MARGE_CONFIRMATION = 0.02 # la relance doit être un peu plus sûre d'elle que le regroupement
MARGE_CONFIRMATION_APPRISE = 0.10   # la même marge, quand le Regroupeur entraîné donne une probabilité
ECART_JOURS_MAX = 4
SEUIL_TRADUCTION = 0.80      # un titre arabe et sa traduction doivent se ressembler au moins autant (mesuré : 0,9 si elle est juste)
RAPIDE_MAX_LUS = 320          # titres que le Classeur relit (environ 1 seconde pour 8 titres sur ce PC)
RAPIDE_MAX_ARTICLES = 260
RAPIDE_MAX_EVENEMENTS = 30
RAPIDE_MAX_REDACTION = 8
RAPIDE_MAX_RELANCES = 10

# Claude (Anthropic)
MODELE_CLAUDE = "claude-opus-5-5"
EFFORT_ANALYSE = "high"
EFFORT_VERIFICATION = "medium"

# Gemini (Google) : Flash-Lite a le quota gratuit le plus large ; RPM limité, d'où la pause entre appels
MODELE_GEMINI = "gemini-3.5-flash-lite"
REFLEXION_GEMINI_ANALYSE = "medium"       # minimal | low | medium | high
REFLEXION_GEMINI_VERIFICATION = "low"
GEMINI_PAUSE_S = 5                        # délai minimal entre deux appels
GEMINI_ATTENTE_QUOTA_S = 60               # attente après une erreur 429, puis nouvel essai
GEMINI_ATTENTE_SURCHARGE_S = 20           # après une erreur 503 (Google surchargé) : 20 s, puis 40, 60, 80
GEMINI_ESSAIS = 5

MAX_ARTICLES_LLM = 250    # plafond d'articles envoyés au LLM par exécution
MAX_TOKENS = 16000


def profil_local() -> dict:
    return PROFILS_LOCAUX[PROFIL_LOCAL]


def modele_actif() -> str:
    if FOURNISSEUR == "local":
        return MODELE_LOCAL or profil_local()["modele"]
    return MODELE_GEMINI if FOURNISSEUR == "gemini" else MODELE_CLAUDE


def appliquer_fournisseur() -> None:
    """Adapte les plafonds au modèle local, plus lent et moins capable ; sans effet pour les API."""
    global MAX_ARTICLES_LLM, MAX_RELANCES, MAX_CANDIDATS
    if FOURNISSEUR == "local":
        p = profil_local()
        MAX_ARTICLES_LLM, MAX_RELANCES, MAX_CANDIDATS = p["max_articles"], p["max_relances"], p["max_candidats"]


# --- Vérification ---------------------------------------------------------
MIN_SOURCES = 5           # règle des 5 sources indépendantes
SEUIL_PARTIEL = 3
MAX_RELANCES = 10         # événements re-vérifiés au plus par exécution
MAX_CANDIDATS = 40        # articles examinés au plus par relance

# --- Score ----------------------------------------------------------------
CATEGORIES = {
    "securite_maritime": ("Sécurité maritime (mer Rouge, Bab el-Mandeb)", 0.25),
    "corridor_ethiopien": ("Corridor éthiopien", 0.25),
    "piraterie": ("Piraterie (golfe d'Aden, bassin somalien)", 0.15),
    "operations_portuaires": ("Opérations portuaires", 0.15),
    "commerce_fret": ("Commerce et fret", 0.10),
    "geopolitique": ("Géopolitique et diplomatie", 0.05),
    "environnement": ("Environnement et météo", 0.05),
}

POIDS_CONFIRMATION = {
    "confirme": 1.0,
    "partiel": 0.5,
    "contradictoire": 0.25,
    "non_confirme": 0.0,
}

POIDS_PROXIMITE = {"port": 1.0, "zone": 0.7, "regional": 0.4}

DEMI_VIE_JOURS = 7        # le poids d'un événement est divisé par deux chaque semaine
SEUIL_ORANGE = 35
SEUIL_ROUGE = 65
