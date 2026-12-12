"""Analyse par le LLM (Ollama en local, Gemini ou Claude) : regroupement en événements, confirmation, synthèse."""

from __future__ import annotations

import difflib
import json
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path

import requests

try:
    import anthropic
except ImportError:  # inutile en mode local
    anthropic = None

import config
import referentiel
from collecte import Article

_client = None

# Fonction appelée pendant que le modèle local écrit, définie par main.py : elle reçoit un court message
SUIVI = None

# Fichier trace.jsonl de l'exécution en cours, défini par main.py : une ligne par appel au modèle
TRACE: Path | None = None


def _cli():
    global _client
    if anthropic is None:
        raise ErreurModele("Le paquet anthropic n'est pas installé : pip install anthropic.")
    if _client is None:
        _client = anthropic.Anthropic()  # lit ANTHROPIC_API_KEY dans l'environnement
    return _client


def _tracer(entree: dict) -> None:
    if TRACE is not None:
        with TRACE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")


class ErreurModele(RuntimeError):
    """Réponse inutilisable (refus, troncature) : le message est affiché tel quel dans l'interface."""


class PanneOllama(ErreurModele):
    """Ollama a planté ou ne répond plus : l'appel mérite un nouvel essai."""


# Ce que l'agent n'a pas pu analyser (lot perdu...) : affiché dans l'interface et dans le rapport, pour
# qu'un score calculé sur une partie des articles ne passe pas pour un score complet
AVERTISSEMENTS: list[str] = []


# --- Modèle local (Ollama, sur ce PC ou sur un serveur GPU) -------------------------

def _ollama_appel(systeme: str, contenu: str, schema: dict, trace: dict) -> str:
    for essai in range(1, config.OLLAMA_ESSAIS + 1):
        try:
            return _ollama_essai(systeme, contenu, schema, trace)
        except (PanneOllama, requests.RequestException) as exc:
            panne = exc if isinstance(exc, PanneOllama) else PanneOllama(
                f"Ollama ne répond pas à {config.OLLAMA_URL.split('@')[-1]} : ouvrez l'application Ollama (ou le tunnel), "
                "puis relancez.")
            if essai == config.OLLAMA_ESSAIS:
                raise panne from exc
            print(f"    Ollama a lâché, essai {essai + 1}/{config.OLLAMA_ESSAIS} dans {config.OLLAMA_PAUSE_S} s", flush=True)
            if SUIVI:
                SUIVI(f"Ollama redémarre, essai {essai + 1}/{config.OLLAMA_ESSAIS}")
            time.sleep(config.OLLAMA_PAUSE_S)  # laisse à Ollama le temps de recharger le modèle


def _ollama_essai(systeme: str, contenu: str, schema: dict, trace: dict) -> str:
    p = config.profil_local()
    modele = config.modele_actif()
    # Ollama tronque sans prévenir une consigne trop longue : on refuse plutôt que d'analyser un texte coupé
    estimation = (len(systeme) + len(contenu)) // 3
    if estimation + p["num_predict"] > p["num_ctx"]:
        raise ErreurModele(f"Texte trop long pour le modèle local (environ {estimation} tokens) : "
                           "réduisez « lot » ou augmentez « num_ctx » dans config.py.")
    corps = {
        "model": modele, "stream": True, "think": p["reflexion"], "format": schema, "keep_alive": "5m",
        "options": {"temperature": 0, "num_ctx": p["num_ctx"], "num_predict": p["num_predict"],
                    **({"num_thread": p["num_thread"]} if p.get("num_thread") else {})},
        "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": contenu}],
    }
    textes, pensees, fin = [], [], {}
    n, dernier = 0, 0.0
    if SUIVI:
        SUIVI(f"{modele} lit les articles")
    # Lecture longue : sur un PC sans GPU, le premier mot peut arriver après plusieurs minutes
    with requests.post(f"{config.OLLAMA_URL}/api/chat", json=corps, stream=True, timeout=(5, 1800)) as reponse:
        if reponse.status_code == 404:
            raise ErreurModele(f"Le modèle {modele} n'est pas installé dans Ollama : lancez « ollama pull {modele} ».")
        if not reponse.ok:
            raise (PanneOllama if reponse.status_code >= 500 else ErreurModele)(
                f"Erreur d'Ollama ({reponse.status_code}) : {reponse.text[:300]}")
        for ligne in reponse.iter_lines():
            if not ligne:
                continue
            bloc = json.loads(ligne)
            if bloc.get("error"):
                raise PanneOllama(f"Erreur d'Ollama : {bloc['error']}")
            message = bloc.get("message") or {}
            textes.append(message.get("content") or "")
            pensees.append(message.get("thinking") or "")
            n += 1
            if SUIVI and time.monotonic() - dernier > 2:
                dernier = time.monotonic()
                SUIVI(f"{modele} écrit, {n} tokens")
            if bloc.get("done"):
                fin = bloc
    if not fin:
        raise PanneOllama("Ollama a coupé la réponse avant la fin.")
    trace.update(
        modele_servi=fin.get("model", modele),
        stop_reason=fin.get("done_reason"),
        tokens_entree=fin.get("prompt_eval_count"),
        tokens_sortie=fin.get("eval_count"),
        raisonnement=["".join(pensees)] if any(pensees) else [],
    )
    if fin.get("done_reason") == "length":
        raise ErreurModele("Réponse tronquée : augmentez « num_predict » ou réduisez « lot » dans config.py.")
    return "".join(textes)


# --- Claude (Anthropic) --------------------------------------------------------

def _claude(systeme: str, contenu: str, schema: dict, effort: str, trace: dict) -> str:
    reponse = _cli().beta.messages.create(
        model=config.MODELE_CLAUDE,
        max_tokens=config.MAX_TOKENS,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # si le modèle décline, l'API relance sur un modèle de repli
        thinking={"type": "adaptive", "display": "summarized"},  # résumé du raisonnement, affiché dans l'interface
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        system=systeme,
        messages=[{"role": "user", "content": contenu}],
    )
    trace.update(
        modele_servi=reponse.model,
        stop_reason=reponse.stop_reason,
        request_id=getattr(reponse, "_request_id", None),
        tokens_entree=reponse.usage.input_tokens,
        tokens_sortie=reponse.usage.output_tokens,
        raisonnement=[b.thinking for b in reponse.content if b.type == "thinking" and b.thinking],
    )
    if reponse.stop_reason == "refusal":
        raise ErreurModele(f"Requête déclinée : {reponse.stop_details}")
    if reponse.stop_reason == "max_tokens":
        raise ErreurModele("Réponse tronquée : réduisez MAX_ARTICLES_LLM ou augmentez MAX_TOKENS.")
    return next(b.text for b in reponse.content if b.type == "text")


# --- Gemini (Google, offre gratuite) ---------------------------------------------

_gemini = None
_dernier_appel_gemini = 0.0


def _schema_gemini(schema):
    """Gemini : une énumération d'entiers devient un intervalle minimum / maximum."""
    if isinstance(schema, dict):
        s = {k: _schema_gemini(v) for k, v in schema.items()}
        if s.get("type") == "integer" and isinstance(s.get("enum"), list):
            valeurs = s.pop("enum")
            s.update(minimum=min(valeurs), maximum=max(valeurs))
        return s
    if isinstance(schema, list):
        return [_schema_gemini(v) for v in schema]
    return schema


def _gemini_appel(systeme: str, contenu: str, schema: dict, niveau: str, trace: dict) -> str:
    global _gemini, _dernier_appel_gemini
    from google import genai
    from google.genai import errors, types

    if _gemini is None:
        _gemini = genai.Client()  # lit GEMINI_API_KEY (ou GOOGLE_API_KEY) dans l'environnement
    reglages = types.GenerateContentConfig(
        system_instruction=systeme,
        response_mime_type="application/json",
        response_json_schema=_schema_gemini(schema),
        thinking_config=types.ThinkingConfig(include_thoughts=True, thinking_level=niveau),
        max_output_tokens=config.MAX_TOKENS,
    )
    for essai in range(1, config.GEMINI_ESSAIS + 1):
        attente = config.GEMINI_PAUSE_S - (time.monotonic() - _dernier_appel_gemini)
        if attente > 0:
            time.sleep(attente)  # respecte la limite de requêtes par minute de l'offre gratuite
        _dernier_appel_gemini = time.monotonic()
        try:
            reponse = _gemini.models.generate_content(model=config.MODELE_GEMINI, contents=contenu, config=reglages)
            break
        except errors.ClientError as exc:
            if exc.code != 429 or essai == config.GEMINI_ESSAIS:
                raise
            print(f"    Quota Gemini atteint, nouvel essai dans {config.GEMINI_ATTENTE_QUOTA_S} s", flush=True)
            time.sleep(config.GEMINI_ATTENTE_QUOTA_S)
        except errors.ServerError as exc:   # 500, 503 : Google est surchargé, c'est en général passager
            if essai == config.GEMINI_ESSAIS:
                raise
            pause = config.GEMINI_ATTENTE_SURCHARGE_S * essai
            print(f"    Gemini surchargé ({exc.code}), essai {essai + 1}/{config.GEMINI_ESSAIS} dans {pause} s", flush=True)
            if SUIVI:
                SUIVI(f"Gemini surchargé, nouvel essai dans {pause} s")
            time.sleep(pause)

    candidat = reponse.candidates[0] if reponse.candidates else None
    parties = (candidat.content.parts if candidat and candidat.content else None) or []
    usage = reponse.usage_metadata
    fin = candidat.finish_reason.name if candidat and candidat.finish_reason else "INCONNU"
    trace.update(
        modele_servi=reponse.model_version or config.MODELE_GEMINI,
        stop_reason=fin,
        request_id=reponse.response_id,
        tokens_entree=usage.prompt_token_count if usage else None,
        tokens_sortie=((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)) if usage else None,
        raisonnement=[p.text for p in parties if p.thought and p.text],
    )
    if fin == "MAX_TOKENS":
        raise ErreurModele("Réponse tronquée : réduisez MAX_ARTICLES_LLM ou augmentez MAX_TOKENS.")
    texte = "".join(p.text for p in parties if p.text and not p.thought)
    if not texte:
        raise ErreurModele(f"Gemini n'a renvoyé aucune réponse (fin : {fin}).")
    return texte


# --- Appel commun, tracé ---------------------------------------------------------

def _appel_json(etape: str, systeme: str, contenu: str, schema: dict, effort: str, reflexion_gemini: str) -> dict:
    """Un appel au modèle configuré, dont la réponse est un JSON conforme à `schema`, tracé dans TRACE."""
    gemini, local = config.FOURNISSEUR == "gemini", config.FOURNISSEUR == "local"
    trace = {
        "horodatage": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "etape": etape,
        "fournisseur": config.FOURNISSEUR,
        "modele": config.modele_actif(),
        "effort": f"profil {config.PROFIL_LOCAL}" if local else reflexion_gemini if gemini else effort,
        "systeme": systeme,
        "entree": contenu,
    }
    debut = time.perf_counter()
    try:
        if local:
            texte = _ollama_appel(systeme, contenu, schema, trace)
        elif gemini:
            texte = _gemini_appel(systeme, contenu, schema, reflexion_gemini, trace)
        else:
            texte = _claude(systeme, contenu, schema, effort, trace)
        sortie = json.loads(texte)
    except Exception as exc:
        trace.update(duree_s=round(time.perf_counter() - debut, 1), erreur=message_erreur(exc) or f"{type(exc).__name__} : {exc}")
        _tracer(trace)
        raise
    trace.update(duree_s=round(time.perf_counter() - debut, 1), sortie=sortie)
    _tracer(trace)
    return sortie


def message_erreur(exc: Exception) -> str | None:
    """Message clair pour les erreurs connues des trois fournisseurs, None sinon."""
    if isinstance(exc, ErreurModele):
        return str(exc)
    if isinstance(exc, json.JSONDecodeError):
        return "Le modèle a renvoyé un JSON invalide."
    if anthropic is not None:
        if isinstance(exc, anthropic.AuthenticationError):
            return "Clé API Anthropic absente ou invalide : définissez ANTHROPIC_API_KEY."
        if isinstance(exc, anthropic.RateLimitError):
            return "Limite de débit de l'API Anthropic atteinte : réessayez dans une minute."
        if isinstance(exc, anthropic.APIStatusError):
            return f"Erreur de l'API Anthropic ({exc.status_code}) : {exc.message}"
        if isinstance(exc, anthropic.APIConnectionError):
            return "Impossible de joindre l'API Anthropic : vérifiez la connexion."
    try:
        from google.genai import errors
    except ImportError:
        return None
    if isinstance(exc, errors.APIError):
        if exc.code == 429:
            return ("Quota gratuit Gemini épuisé (requêtes par minute ou par jour). Le quota quotidien "
                    "repart à minuit, heure du Pacifique ; réduisez MAX_RELANCES pour consommer moins.")
        if exc.code in (400, 401, 403) and "key" in str(exc).lower():
            return "Clé Gemini absente ou invalide : définissez GEMINI_API_KEY."
        return f"Erreur de l'API Gemini ({exc.code}) : {exc.message}"
    if isinstance(exc, ValueError) and any(m in str(exc).lower() for m in ("api key", "api_key")):
        return "Clé Gemini absente : définissez GEMINI_API_KEY."
    return None


def _lignes(articles: list[Article]) -> str:
    return "\n".join(
        f"[{a.id}] {a.date[:10]} | {a.domaine} | {a.titre}" + (f" — {a.resume[:280]}" if a.resume else "")
        for a in articles
    )


# --- 1. Regroupement en événements -------------------------------------------

REGLE_REPRISES = """- "reprises" : parmi eux, ceux qui reprennent mot pour mot la dépêche d'un autre média (même titre,
  même texte). Ils ne compteront pas comme sources indépendantes.
"""

SYSTEME_ANALYSE = f"""Tu es analyste de crise pour le {config.PORT}. Tu reçois des articles de presse
(identifiant, date, domaine du média, titre, extrait). Tu les regroupes en événements, c'est-à-dire en faits
distincts, et tu qualifies chaque événement. Tu travailles uniquement à partir des articles fournis :
n'ajoute aucun fait, chiffre ou date qui n'y figure pas.

Règles :
- Un événement = un fait précis et daté (une attaque, une frappe, un accord, une grève, une décision).
  Ne fusionne pas deux faits différents parce qu'ils ont le même thème.
- Ignore les articles sans lien avec le port de Djibouti, ses approches maritimes (mer Rouge sud,
  Bab el-Mandeb, golfe d'Aden, bassin somalien) ou le corridor Djibouti-Éthiopie.
- "articles" : tous les identifiants d'articles qui rapportent ce fait.
{REGLE_REPRISES}- "contradiction" : si des articles se contredisent sur le fait central, décris le désaccord en une phrase ;
  sinon chaîne vide.
- "categorie" : securite_maritime, corridor_ethiopien, piraterie, operations_portuaires, commerce_fret,
  geopolitique ou environnement.
- "gravite" pour le port : 1 information, 2 gêne mineure, 3 perturbation, 4 interruption partielle,
  5 arrêt ou attaque majeure.
- "proximite" : port (sur les installations mêmes), zone (approches maritimes ou corridor), regional
  (effet indirect).
- "effet" : risque, opportunite (favorable au port, ex. retour d'armateurs) ou neutre.
- "date" : date du fait au format AAAA-MM-JJ si les articles la donnent, sinon celle de l'article le plus ancien.
- "requete_verification" : 3 à 6 mots-clés en anglais pour retrouver d'autres articles sur ce fait précis.
- "titre" et "resume" en français ; le résumé fait 1 à 2 phrases factuelles.
"""

SCHEMA_EVENEMENTS = {
    "type": "object",
    "properties": {
        "evenements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "titre": {"type": "string"},
                    "resume": {"type": "string"},
                    "categorie": {"type": "string", "enum": list(config.CATEGORIES)},
                    "gravite": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
                    "proximite": {"type": "string", "enum": list(config.POIDS_PROXIMITE)},
                    "effet": {"type": "string", "enum": ["risque", "opportunite", "neutre"]},
                    "date": {"type": "string"},
                    "articles": {"type": "array", "items": {"type": "integer"}},
                    "reprises": {"type": "array", "items": {"type": "integer"}},
                    "contradiction": {"type": "string"},
                    "requete_verification": {"type": "string"},
                },
                "required": [
                    "titre", "resume", "categorie", "gravite", "proximite", "effet", "date",
                    "articles", "reprises", "contradiction", "requete_verification",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["evenements"],
    "additionalProperties": False,
}


# Mode local : un petit modèle traite peu d'articles à la fois. On garde les plus pertinents, on les range
# par ressemblance pour que les articles d'un même fait tombent dans le même lot, puis on fusionne les lots.

_PERTINENCE = [
    (6, ("djibouti", "doraleh", "tadjour", "damerjog")),
    (4, ("bab el-mandeb", "bab el mandeb", "bab al-mandab", "bab-el-mandeb")),
    (3, ("golfe d'aden", "golfe d’aden", "gulf of aden", "pirate", "piracy", "hijack")),
    (2, ("red sea", "mer rouge", "houthi", "ethiop", "éthiop", "érythrée", "eritrea", "berbera", "assab", "suez")),
    (1, ("port", "ship", "vessel", "navire", "cargo", "tanker", "pétrolier", "corridor", "freight", "fret")),
]
_MOTS_VIDES = set("dans pour avec sans leur leurs cette plus mais entre vers sous après avant selon contre "
                  "from with that this into over after amid says will have been their about near".split())


def _pertinence(a: Article) -> int:
    t = f"{a.titre} {a.resume}".lower()
    return sum(poids for poids, mots in _PERTINENCE if any(m in t for m in mots))


def _mots(a: Article) -> set[str]:
    return {m for m in re.findall(r"[a-zà-ÿ]{4,}", a.titre.lower()) if m not in _MOTS_VIDES}


def _lots(articles: list[Article], taille: int) -> list[list[Article]]:
    """Chaîne chaque article à celui qui lui ressemble le plus, puis découpe la chaîne."""
    if taille <= 0 or len(articles) <= taille:
        return [articles]
    reste = [(a, _mots(a)) for a in articles]
    courant = reste.pop(0)
    chaine = [courant[0]]
    while reste:
        k = max(range(len(reste)),
                key=lambda i: len(courant[1] & reste[i][1]) / (len(courant[1] | reste[i][1]) or 1))
        courant = reste.pop(k)
        chaine.append(courant[0])
    return [chaine[i: i + taille] for i in range(0, len(chaine), taille)]


def _reprises(ids: list[int], par_id: dict[int, Article]) -> list[int]:
    """Articles au titre quasi identique à un autre du même événement : dépêche reprise mot pour mot."""
    vus, reprises = [], []
    for i in ids:
        titre = par_id[i].titre.lower()
        if any(difflib.SequenceMatcher(None, titre, v).ratio() > 0.9 for v in vus):
            reprises.append(i)
        else:
            vus.append(titre)
    return reprises


def _schema_local() -> dict:
    """Même schéma, sans « reprises » (calculé) et borné pour éviter qu'un petit modèle boucle."""
    schema = json.loads(json.dumps(SCHEMA_EVENEMENTS))
    tableau = schema["properties"]["evenements"]
    tableau["maxItems"] = 10
    item = tableau["items"]
    del item["properties"]["reprises"]
    item["required"].remove("reprises")
    item["properties"]["articles"].update(minItems=1, maxItems=20)
    return schema


SYSTEME_FUSION = """Tu reçois une liste d'événements numérotés. Certains décrivent EXACTEMENT le même fait
(même action, mêmes acteurs, même date) avec des mots différents. Donne les groupes de numéros à fusionner.
Deux faits du même thème mais différents ne vont pas ensemble. Dans le doute, ne fusionne pas.
N'écris que les groupes d'au moins deux numéros ; s'il n'y en a aucun, renvoie une liste vide."""

SCHEMA_FUSION = {
    "type": "object",
    "properties": {"groupes": {"type": "array", "maxItems": 10, "items": {
        "type": "array", "minItems": 2, "maxItems": 6, "items": {"type": "integer"}}}},
    "required": ["groupes"],
    "additionalProperties": False,
}


def _ecart_jours(a: dict, b: dict) -> int:
    try:
        return abs((date.fromisoformat(a["date"][:10]) - date.fromisoformat(b["date"][:10])).days)
    except ValueError:
        return 99


def _fusionner(evenements: list[dict]) -> list[dict]:
    """Réunit les événements identiques venus de lots différents, sur proposition du modèle."""
    lignes = "\n".join(f"[{k}] {ev['date']} | {ev['categorie']} | {ev['titre']}" for k, ev in enumerate(evenements))
    try:
        groupes = _appel_json("Fusion des lots", SYSTEME_FUSION, f"Événements :\n{lignes}", SCHEMA_FUSION, "", "")["groupes"]
    except (ErreurModele, json.JSONDecodeError) as exc:
        print(f"    Fusion ignorée : {message_erreur(exc)}", flush=True)
        return evenements
    absorbes = set()
    for groupe in groupes:
        membres = [k for k in dict.fromkeys(groupe) if 0 <= k < len(evenements) and k not in absorbes]
        if len(membres) < 2:
            continue
        chef = max(membres, key=lambda k: len(evenements[k]["articles"]))
        for k in membres:
            # Garde-fou : jamais deux faits éloignés dans le temps ou de catégories différentes
            if k == chef or _ecart_jours(evenements[k], evenements[chef]) > 3 \
                    or evenements[k]["categorie"] != evenements[chef]["categorie"]:
                continue
            evenements[chef]["articles"] += [i for i in evenements[k]["articles"] if i not in evenements[chef]["articles"]]
            absorbes.add(k)
    return [ev for k, ev in enumerate(evenements) if k not in absorbes]


def _extraire_local(articles: list[Article]) -> list[dict]:
    utiles = [a for a in articles if _pertinence(a) >= 2]
    utiles.sort(key=lambda a: (_pertinence(a), a.date), reverse=True)
    retenus = utiles[: config.MAX_ARTICLES_LLM]
    par_id = {a.id: a for a in retenus}
    lots = _lots(retenus, config.profil_local()["lot"])
    print(f"    {len(retenus)} articles pertinents sur {len(articles)}, en {len(lots)} lot(s)", flush=True)

    consigne = SYSTEME_ANALYSE.replace(REGLE_REPRISES, "")
    schema, evenements, erreur, pris = _schema_local(), [], None, set()
    for n, lot in enumerate(lots, 1):
        print(f"    Lot {n}/{len(lots)} : {len(lot)} articles", flush=True)
        ids_lot = {a.id for a in lot}
        try:
            donnees = _appel_json(f"Regroupement, lot {n}/{len(lots)}", consigne,
                                  f"Articles collectés ({len(lot)}) :\n\n{_lignes(lot)}", schema, "", "")
        except (ErreurModele, json.JSONDecodeError) as exc:  # un lot raté ne perd pas les autres
            erreur = exc
            print(f"    Lot {n} ignoré : {message_erreur(exc)}", flush=True)
            AVERTISSEMENTS.append(f"Lot {n}/{len(lots)} non analysé : {len(lot)} articles sur {len(retenus)} n'ont pas été lus.")
            continue
        for ev in donnees["evenements"]:
            # un identifiant inventé, ou déjà attribué à un autre fait, est écarté
            ev["articles"] = [i for i in dict.fromkeys(ev["articles"]) if i in ids_lot and i not in pris]
            pris.update(ev["articles"])
            if ev["articles"]:
                evenements.append(ev)
        print(f"    {len(evenements)} événements jusqu'ici", flush=True)
    if not evenements and erreur is not None:
        raise erreur
    if len(lots) > 1 and len(evenements) > 1:
        evenements = _fusionner(evenements)
    for ev in evenements:
        ev["reprises"] = _reprises(ev["articles"], par_id)
        if ev["effet"] == "risque":  # un petit modèle sous-estime : la grille métier fixe un plancher
            ev["gravite"] = max(ev["gravite"], referentiel.gravite_fait(
                [(par_id[i].domaine, par_id[i].titre) for i in ev["articles"] if par_id[i].domaine not in config.AGREGATEURS]))
    return evenements


def extraire_evenements(articles: list[Article]) -> list[dict]:
    if config.FOURNISSEUR == "local":
        return _extraire_local(articles)
    retenus = sorted(articles, key=lambda a: a.date, reverse=True)[: config.MAX_ARTICLES_LLM]
    ids_valides = {a.id for a in retenus}
    donnees = _appel_json(
        "Regroupement en événements",
        SYSTEME_ANALYSE,
        f"Articles collectés ({len(retenus)}) :\n\n{_lignes(retenus)}",
        SCHEMA_EVENEMENTS,
        config.EFFORT_ANALYSE,
        config.REFLEXION_GEMINI_ANALYSE,
    )
    evenements = []
    for ev in donnees["evenements"]:
        ev["articles"] = [i for i in dict.fromkeys(ev["articles"]) if i in ids_valides]
        ev["reprises"] = [i for i in ev["reprises"] if i in ev["articles"]]
        if ev["articles"]:
            evenements.append(ev)
    return evenements


# --- 2. Confirmation des articles trouvés par la relance -----------------------

SYSTEME_CONFIRMATION = """Tu vérifies si des articles candidats rapportent un fait précis.
Pour chaque candidat, décide s'il rapporte LE MÊME fait (même événement, même date approximative),
s'il le contredit, ou s'il est hors sujet. Un article sur le même thème mais un autre fait est hors sujet.
Réponds uniquement à partir des titres et extraits fournis."""

SCHEMA_CONFIRMATION = {
    "type": "object",
    "properties": {
        "confirment": {"type": "array", "items": {"type": "integer"}},
        "contredisent": {"type": "array", "items": {"type": "integer"}},
        "desaccord": {"type": "string"},
    },
    "required": ["confirment", "contredisent", "desaccord"],
    "additionalProperties": False,
}


def confirmer(evenement: dict, candidats: list[Article]) -> dict:
    contenu = (
        f"Fait à vérifier ({evenement['date']}) : {evenement['titre']}\n{evenement['resume']}\n\n"
        f"Articles candidats :\n{_lignes(candidats)}\n\n"
        "Si des candidats contredisent le fait, décris le désaccord en une phrase dans \"desaccord\", sinon chaîne vide."
    )
    try:
        return _appel_json(f"Confirmation : {evenement['titre']}", SYSTEME_CONFIRMATION, contenu,
                           SCHEMA_CONFIRMATION, config.EFFORT_VERIFICATION, config.REFLEXION_GEMINI_VERIFICATION)
    except (ErreurModele, json.JSONDecodeError) as exc:  # réponse inutilisable : aucune source ajoutée
        print(f"    Confirmation ignorée : {message_erreur(exc)}", flush=True)
        return {"confirment": [], "contredisent": [], "desaccord": ""}


# --- 3. Synthèse de l'état de situation --------------------------------------

SYSTEME_SYNTHESE = f"""Tu rédiges l'état de situation du {config.PORT} pour un responsable portuaire.
Tu reçois des événements déjà vérifiés, avec leur niveau de confirmation et les scores de risque.
Règles : n'utilise que ces événements ; signale explicitement ce qui est partiel, contradictoire ou
non confirmé ; phrases courtes, en français, sans jargon ; pas d'invention de chiffres."""

SCHEMA_SYNTHESE = {
    "type": "object",
    "properties": {
        "synthese": {"type": "string"},
        "vigilance": {"type": "array", "items": {"type": "string"}},
        "recommandations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["synthese", "vigilance", "recommandations"],
    "additionalProperties": False,
}


def synthetiser(evenements: list[dict], scores: dict) -> dict:
    resume_ev = [
        {k: ev[k] for k in ("titre", "resume", "categorie", "gravite", "effet", "date", "statut", "nb_sources", "contradiction")}
        for ev in evenements
    ]
    contenu = (
        "Scores de risque :\n" + json.dumps(scores, ensure_ascii=False, indent=1)
        + "\n\nÉvénements :\n" + json.dumps(resume_ev, ensure_ascii=False, indent=1)
        + "\n\nProduis : une synthèse de 4 à 6 phrases, 3 à 5 points de vigilance, 3 à 5 recommandations."
    )
    return _appel_json("Synthèse", SYSTEME_SYNTHESE, contenu, SCHEMA_SYNTHESE, config.EFFORT_ANALYSE,
                       config.REFLEXION_GEMINI_ANALYSE)
