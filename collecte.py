"""Collecte des articles : Google News (RSS), Bing News quand Google refuse, GDELT DOC 2.0 (API JSON) et flux RSS directs."""

from __future__ import annotations

import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, quote_plus, urlparse

import feedparser
import requests
import tldextract

import config

USER_AGENT = "Mozilla/5.0 (compatible; agent-etat-port/0.1; projet universitaire)"
_extracteur = tldextract.TLDExtract(suffix_list_urls=())  # liste des suffixes embarquée, sans réseau


@dataclass
class Article:
    titre: str
    url: str
    domaine: str      # domaine enregistrable du média d'origine (ex. aljazeera.com)
    media: str        # nom lisible du média
    date: str         # ISO 8601, UTC
    resume: str
    origine: str      # google_news | bing_news | gdelt | rss
    langue: str = ""
    id: int = -1

    def to_dict(self) -> dict:
        return asdict(self)


def domaine_de(url: str) -> str:
    """Domaine enregistrable : english.ahram.org.eg -> ahram.org.eg."""
    ext = _extracteur(url)
    dom = getattr(ext, "top_domain_under_public_suffix", None) or ext.registered_domain
    if not dom:
        dom = urlparse(url).netloc.split(":")[0].removeprefix("www.")
    dom = dom.lower()
    return config.ALIAS_MEDIAS.get(dom, dom)


def _texte_brut(s: str, limite: int = 400) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(re.sub(r"\s+", " ", s)).strip()
    return s[:limite]


def _date_entree(entry) -> datetime | None:
    for cle in ("published_parsed", "updated_parsed"):
        t = entry.get(cle)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    return None


def _recent(d: datetime | None, jours: int) -> bool:
    return d is not None and d >= datetime.now(timezone.utc) - timedelta(days=jours)


def _get(url: str, **kw) -> requests.Response:
    return requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=(6, 15), **kw)


# --- Google News -----------------------------------------------------------

LOCALES = {"fr": "hl=fr&gl=FR&ceid=FR:fr", "en": "hl=en-US&gl=US&ceid=US:en", "ar": "hl=ar&gl=EG&ceid=EG:ar",
           "so": "hl=en-US&gl=US&ceid=US:en"}


_google = threading.Lock()     # deux demandes ne partent jamais en même temps
_google_refuse = threading.Event()   # Google refuse ce serveur (cas des hébergeurs comme Render) : on passe par Bing News


def google_news(requete: str, langue: str, jours: int, periode: tuple[date, date] | None = None) -> list[Article]:
    """Les articles des derniers jours, ou ceux d'une période passée (du premier jour inclus au dernier exclu)."""
    if _google_refuse.is_set() and not periode:
        return bing_news(requete, langue, jours)
    quand = f"after:{periode[0]}+before:{periode[1]}" if periode else f"when:{jours}d"
    url = f"https://news.google.com/rss/search?q={quote_plus(requete)}+{quand}&{LOCALES[langue]}"
    with _google:
        time.sleep(0.7)  # Google refuse les demandes trop rapprochées
    reponse = _get(url)
    if reponse.status_code == 429:
        time.sleep(8)
        reponse = _get(url)
    if reponse.status_code in (429, 503) and not periode:
        if not _google_refuse.is_set():
            _google_refuse.set()
            print("    Google News refuse ce serveur : les recherches passent par Bing News.", flush=True)
        return bing_news(requete, langue, jours)
    reponse.raise_for_status()  # sans cela, un refus de Google passerait pour « aucun article »
    flux = feedparser.parse(reponse.content)
    articles = []
    for e in flux.entries:
        d = _date_entree(e)
        if not (d and periode[0] <= d.date() < periode[1] if periode else _recent(d, jours)):
            continue
        source = e.get("source") or {}
        site = source.get("href") or ""
        media = source.get("title") or ""
        titre = e.get("title", "")
        if media and titre.endswith(f" - {media}"):
            titre = titre[: -len(media) - 3]
        articles.append(Article(
            titre=titre.strip(),
            url=e.get("link", ""),
            domaine=domaine_de(site) if site else "inconnu",
            media=media or site,
            date=d.isoformat(),
            resume=_texte_brut(e.get("summary", "")),
            origine="google_news",
            langue=langue,
        ))
    return articles


# --- Bing News --------------------------------------------------------------

MARCHES_BING = {"fr": "fr-FR", "en": "en-US", "ar": "ar-EG", "so": "en-US"}


def bing_news(requete: str, langue: str, jours: int) -> list[Article]:
    """Le secours de Google News : moins d'articles, mais chacun donne l'adresse et le nom du média d'origine."""
    intervalle = "7" if jours <= 1 else "8" if jours <= 7 else "9"     # 24 h, 7 jours ou 30 jours
    reponse = _get("https://www.bing.com/news/search",
                   params={"q": requete, "format": "rss", "mkt": MARCHES_BING[langue], "qft": f'interval="{intervalle}"'})
    reponse.raise_for_status()
    articles = []
    for e in feedparser.parse(reponse.content).entries:
        d = _date_entree(e)
        if not _recent(d, jours):
            continue
        lien = e.get("link", "")
        url = parse_qs(urlparse(lien).query).get("url", [lien])[0]   # Bing passe par une redirection : on garde l'adresse du média
        articles.append(Article(
            titre=e.get("title", "").strip(),
            url=url,
            domaine=domaine_de(url),
            media=e.get("news_source") or domaine_de(url),
            date=d.isoformat(),
            resume=_texte_brut(e.get("summary", "")),
            origine="bing_news",
            langue=langue,
        ))
    return articles


# --- GDELT ------------------------------------------------------------------

_refus_gdelt = 0


def _refuse_gdelt(requete: str, motif: str) -> list[Article]:
    """Note un refus. Après plusieurs, GDELT est abandonné : attendre ses refus a déjà coûté 11 minutes à une analyse."""
    global _refus_gdelt
    _refus_gdelt += 1
    print(f"    GDELT a refusé « {requete} » : {motif}")
    if _refus_gdelt >= config.GDELT_REFUS_MAX and config.GDELT_ACTIF:
        config.GDELT_ACTIF = False
        print("    GDELT ne répond pas : l'analyse continue sans lui.")
    return []


def gdelt(requete: str, jours: int) -> list[Article]:
    # GDELT : mots séparés = ET logique ; les mots de moins de 3 lettres font échouer la requête
    mots = [m for m in re.split(r"[\s'’\-]+", requete) if len(m) >= 3]
    q = " ".join(mots)
    url = (
        "https://api.gdeltproject.org/api/v2/doc/doc"
        f"?query={quote_plus(q)}&mode=artlist&format=json"
        f"&maxrecords={config.GDELT_MAX_PAR_REQUETE}&timespan={jours}d&sort=datedesc"
    )
    for essai in range(2):
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=config.GDELT_TIMEOUT_S)
        except requests.RequestException as exc:
            return _refuse_gdelt(requete, type(exc).__name__)
        try:
            donnees = r.json()
            break
        except ValueError:  # GDELT renvoie du texte quand il refuse la requête
            if "limit requests" in r.text and essai == 0:
                time.sleep(2 * config.GDELT_PAUSE_S)  # trop rapide : on attend puis on réessaie une fois
                continue
            return _refuse_gdelt(requete, r.text[:60].strip())
    articles = []
    for a in donnees.get("articles", []):
        try:
            d = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        if not _recent(d, jours):
            continue
        articles.append(Article(
            titre=_texte_brut(a.get("title", ""), 300),
            url=a.get("url", ""),
            domaine=domaine_de(a.get("url", "")),
            media=a.get("domain", ""),
            date=d.isoformat(),
            resume="",
            origine="gdelt",
            langue=a.get("language", ""),
        ))
    return articles


# --- Flux RSS directs ---------------------------------------------------------

def _pertinent(texte: str) -> bool:
    t = texte.lower()
    return any(m in t for m in config.MOTS_CLES)


def flux_rss(nom: str, url: str, jours: int) -> list[Article]:
    flux = feedparser.parse(_get(url).content)
    articles = []
    for e in flux.entries:
        d = _date_entree(e)
        titre = _texte_brut(e.get("title", ""), 300)
        resume = _texte_brut(e.get("summary", ""))
        if not _recent(d, jours) or not _pertinent(f"{titre} {resume}"):
            continue
        lien = e.get("link", "")
        articles.append(Article(
            titre=titre, url=lien, domaine=domaine_de(lien) if lien else nom,
            media=nom, date=d.isoformat(), resume=resume, origine="rss",
        ))
    return articles


# --- Orchestration ----------------------------------------------------------

def _cle_titre(a: Article) -> str:
    return re.sub(r"[\W_]", "", a.titre.lower())[:90]     # \w garde aussi l'alphabet arabe


def dedoublonner(articles: list[Article]) -> list[Article]:
    vus_url, vus_titre, uniques = set(), set(), []
    for a in sorted(articles, key=lambda x: x.origine != "rss"):  # garder l'URL directe en priorité
        cle_t = (a.domaine, _cle_titre(a))
        if not a.titre or a.url in vus_url or cle_t in vus_titre:
            continue
        vus_url.add(a.url)
        vus_titre.add(cle_t)
        uniques.append(a)
    return uniques


AVERTISSEMENTS: list[str] = []


def _securise(nom: str, fonction, *args) -> list[Article]:
    try:
        res = fonction(*args)
        print(f"  {nom:<55} {len(res):>4} articles", flush=True)
        return res
    except Exception as exc:  # une source en panne ne doit pas arrêter la collecte
        print(f"  {nom:<55} ERREUR : {exc}")
        return []


def collecter(jours: int = config.JOURS, requetes: dict | None = None, avec_rss: bool = True) -> list[Article]:
    requetes = requetes or config.REQUETES
    bruts: list[Article] = []
    vides = []
    demandes = [(langue, q) for langue, liste in requetes.items() for q in liste]
    sites = list(config.FLUX_RSS.items()) if avec_rss else []
    # Attendre un site ne fatigue pas le PC : on en attend plusieurs à la fois
    with ThreadPoolExecutor(6) as equipe:
        news = [equipe.submit(_securise, f"Google News [{langue}] {q}", google_news, q, langue, jours) for langue, q in demandes]
        flux = [equipe.submit(_securise, f"RSS {nom}", flux_rss, nom, url, jours) for nom, url in sites]
        for demande, futur in zip(demandes, news):
            bruts += futur.result()
            # En arabe et en somali, une recherche sans résultat est normale : on n'insiste pas
            if not futur.result() and demande[0] in ("fr", "en"):
                vides.append(demande)
        for futur in flux:
            bruts += futur.result()
    # Google répond parfois à vide : on insiste avant de croire qu'il ne se passe rien
    for pause in (4, 10):
        if not vides:
            break
        time.sleep(pause)
        restent = []
        for langue, q in vides:
            trouves = _securise(f"Nouvel essai [{langue}] {q}", google_news, q, langue, jours)
            bruts += trouves
            if not trouves:
                restent.append((langue, q))
        vides = restent
    AVERTISSEMENTS[:] = [f"Google News n'a rien renvoyé pour {len(vides)} recherches sur "
                         f"{sum(map(len, requetes.values()))} : la collecte est peut-être incomplète."] if len(vides) > 2 else []
    for langue, q in demandes:
        if config.GDELT_ACTIF and langue in ("fr", "en"):
            bruts += _securise(f"GDELT {q}", gdelt, q, jours)
            time.sleep(config.GDELT_PAUSE_S)
    return dedoublonner(bruts)


def recherche_ciblee(requete: str, jours: int, requete_fr: str | None = None, autres: dict | None = None) -> list[Article]:
    """Recherche de relance pour un événement sous le seuil de sources. `autres` : requêtes en arabe et en somali."""
    bruts = []
    for langue, q in (("en", requete), ("fr", requete if requete_fr is None else requete_fr), *(autres or {}).items()):
        if q:
            bruts += _securise(f"Relance Google News [{langue}] {q}", google_news, q, langue, jours)
    if config.GDELT_ACTIF:
        bruts += _securise(f"Relance GDELT {requete}", gdelt, requete, jours)
        time.sleep(config.GDELT_PAUSE_S)
    return dedoublonner(bruts)
