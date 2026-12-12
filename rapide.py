"""Analyse rapide, pour un PC sans carte graphique.

Écrire est ce qui coûte le plus cher à un modèle local (2 à 4 mots par seconde sur ce PC). Ici :
  - un petit modèle d'empreintes (embeddings) regroupe les titres qui parlent du même fait, en quelques secondes ;
  - les règles de referentiel.py donnent la catégorie, l'effet et la gravité ;
  - le modèle de langue n'est appelé qu'à la fin, deux fois : traduire les titres, puis écrire la synthèse.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import date

import numpy as np
import requests

import analyse
import classeur
import config
import medias
import referentiel
import regroupeur
from collecte import Article

_vecteurs: dict[str, dict | list[float]] = {}   # titre -> empreinte, pour ne jamais calculer deux fois
_centres: dict[str, list[float]] = {}            # langue -> empreinte moyenne de ses titres, retirée avant de comparer
_lexical = False                                # vrai si le modèle d'empreintes manque


# --- Empreintes -------------------------------------------------------------------------

_VIDES = set("""dans pour avec sans leur leurs cette plus mais entre vers sous apres avant selon contre from with that this
into over after amid says will have been their about near what when were than they ship ships news port mer red sea rouge
les des une sur aux est par qui que the and for its are has how who why via new says""".split())


def _sac_de_mots(titre: str) -> dict:
    mots = [m for m in re.findall(r"[a-z]{3,}|\d+", referentiel.simple(titre)) if m not in _VIDES]
    sac = Counter(m[:6] for m in mots)  # radical grossier : houthi / houthis, attack / attaque
    norme = math.sqrt(sum(v * v for v in sac.values())) or 1
    return {k: v / norme for k, v in sac.items()}


def _preparer(titres: list[str]) -> None:
    """Calcule en un seul appel les empreintes qui manquent."""
    global _lexical
    manquants = [t for t in dict.fromkeys(titres) if t not in _vecteurs]
    if not manquants:
        return
    if not _lexical:
        try:
            for i in range(0, len(manquants), 32):
                lot = manquants[i: i + 32]
                r = requests.post(f"{config.OLLAMA_URL}/api/embed", timeout=(5, 300), json={
                    "model": config.MODELE_EMPREINTES, "keep_alive": "2m",
                    "input": [f"task: sentence similarity | query: {t}" for t in lot]})
                r.raise_for_status()
                for t, v in zip(lot, r.json()["embeddings"]):
                    _vecteurs[t] = v  # Ollama les renvoie déjà normées
                if analyse.SUIVI:
                    analyse.SUIVI(f"{min(i + 32, len(manquants))} titres comparés sur {len(manquants)}")
            return
        except (requests.RequestException, KeyError, ValueError):
            _lexical = True
            manquants = list(dict.fromkeys([*_vecteurs, *titres]))
            _vecteurs.clear()
            print(f"    Modèle {config.MODELE_EMPREINTES} absent : regroupement par mots communs, moins précis.", flush=True)
            analyse.AVERTISSEMENTS.append(
                f"Regroupement approximatif : installez le modèle avec « ollama pull {config.MODELE_EMPREINTES} ».")
    for t in manquants:
        _vecteurs[t] = _sac_de_mots(t)


def _centrer(titres: list[str]) -> None:
    """Retient l'empreinte moyenne de chaque langue.

    Tous les titres parlent de mer Rouge et de ports : sans retirer ce fond commun, ils se ressemblent tous. Et
    sans le faire langue par langue, deux titres français se ressemblent plus que deux titres sur le même fait.
    """
    _centres.clear()
    _centrees.clear()
    if _lexical:
        return
    if modele := _modele():
        _centres.update(modele.centres)
        return
    tous = list(dict.fromkeys(titres))
    for lg in config.NOMS_LANGUES:
        groupe = [t for t in tous if referentiel.langue(t) == lg]
        base = groupe if len(groupe) >= 8 else tous
        _centres[lg] = [sum(c) / len(base) for c in zip(*(_vecteurs[t] for t in base))]


_centrees: dict[str, list[float]] = {}


def _centree(titre: str) -> list[float]:
    if titre not in _centrees:
        v = [x - m for x, m in zip(_vecteurs[titre], _centres[referentiel.langue(titre)])]
        norme = math.sqrt(sum(x * x for x in v)) or 1
        _centrees[titre] = [x / norme for x in v]
    return _centrees[titre]


def _ressemblance(a: str, b: str) -> float:
    if _lexical:
        return sum(v * _vecteurs[b].get(k, 0) for k, v in _vecteurs[a].items())
    autre_sujet = _categorie(a) != _categorie(b)
    return sum(x * y for x, y in zip(_centree(a), _centree(b))) - config.ECART_SUJETS * autre_sujet


def _seuil() -> float:
    modele = _modele()
    return modele.seuil if modele else config.SEUIL_MOTS if _lexical else config.SEUIL_EMPREINTES


_regroupeur: regroupeur.Regroupeur | bool | None = None


def garder_empreintes(fichier, titres: list[str]) -> None:
    """Enregistre les empreintes des titres : le site répond alors aux questions sans les recalculer."""
    if not _lexical:
        _preparer(titres)
    connus = [t for t in dict.fromkeys(titres) if t in _vecteurs]
    if connus and not _lexical:
        np.savez_compressed(fichier, titres=np.array(connus), vecteurs=np.array([_vecteurs[t] for t in connus], dtype=np.float32))


def reprendre_empreintes(fichier) -> None:
    try:
        z = np.load(fichier)
        _vecteurs.update(zip(map(str, z["titres"]), z["vecteurs"].astype(float)))
    except (OSError, KeyError, ValueError):
        pass


def _modele() -> regroupeur.Regroupeur | None:
    """Le Regroupeur entraîné. Sans empreintes ou sans le fichier du modèle, on revient au simple seuil de ressemblance."""
    global _regroupeur
    if _regroupeur is None:
        _regroupeur = regroupeur.charger() or False
    return None if _lexical else _regroupeur or None


def _parentes(un: list[Article], deux: list[Article]) -> np.ndarray:
    """Pour chaque paire d'articles, à quel point ils racontent le même fait (0 à 1)."""
    proche = np.array([[abs((_jour(a) - _jour(b)).days) <= config.ECART_JOURS_MAX for b in deux] for a in un])
    modele = _modele()
    if not modele:
        S = np.array([[_ressemblance(a.titre, b.titre) for b in deux] for a in un])
        return np.where(proche, S, 0.0)  # même thème, mais trop éloigné dans le temps pour être le même fait
    fiches = {a.titre: regroupeur.lire(a.titre, a.date) for a in (*un, *deux)}
    poids = regroupeur.rarete(list(fiches.values()))
    centre = lambda liste: np.array([_centree(a.titre) for a in liste])
    brut = lambda liste: np.array([_vecteurs[a.titre] for a in liste])
    C, B = centre(un) @ centre(deux).T, brut(un) @ brut(deux).T
    S = np.zeros(proche.shape)
    i, j = np.where(proche)
    if len(i):
        S[i, j] = modele.probabilites([regroupeur.indices({**fiches[un[x].titre], "jour": _jour(un[x])}, {**fiches[deux[y].titre], "jour": _jour(deux[y])},
                                                          C[x, y], B[x, y], poids) for x, y in zip(i, j)])
    return S


# --- Sujet de chaque titre --------------------------------------------------------------------

_sujets: dict[str, str | None] = {}


def _categorie(titre: str) -> str | None:
    """Le sujet d'après les règles, ou d'après le Classeur quand il a rattrapé le titre."""
    return _sujets[titre] if titre in _sujets else referentiel.categorie(titre)


def _classer(articles: list[Article]) -> None:
    """Le Classeur relit les titres que les règles ont écartés."""
    titres = list(dict.fromkeys(a.titre for a in articles if a.titre not in _sujets))
    modele = classeur.charger()
    if not titres or not modele:
        return
    _preparer(titres)
    if not _lexical:
        _sujets.update(zip(titres, modele.sujets(titres, [_vecteurs[t] for t in titres])))


# --- Regroupement ---------------------------------------------------------------------------

def _jour(a: Article) -> date:
    return date.fromisoformat(a.date[:10])


def _grouper(articles: list[Article]) -> list[list[Article]]:
    """Regroupement hiérarchique à lien moyen : on réunit les deux groupes les plus proches tant qu'ils se ressemblent."""
    return [[articles[i] for i in g] for g in regroupeur.grouper(_parentes(articles, articles), _seuil())]


def _medias(articles: list[Article]) -> list[str]:
    return list(dict.fromkeys(a.domaine for a in articles if medias.compte(a.domaine)))


def _central(articles: list[Article]) -> Article:
    """L'article qui donne son titre au fait : parmi les plus proches de tous les autres, un titre clair, français si possible."""
    proche = {id(a): sum(_ressemblance(a.titre, b.titre) for b in articles) / len(articles) for a in articles}
    limite = 0.85 * max(proche.values())
    return min((a for a in articles if proche[id(a)] >= limite), key=lambda a: (
        a.domaine in config.AGREGATEURS, "?" in a.titre or a.titre[:1] in "\"“«'‘", ("fr", "en", "ar", "so").index(referentiel.langue(a.titre)),
        max(0, len(a.titre) - 60) // 15, -proche[id(a)]))


def _est_francais(titre: str) -> bool:
    return referentiel.langue(titre) == "fr"


_LIEUX = set("mandeb mandab djibou dorale aden suez jeddah djedda hodeid mocha damerj farasa yemen berber assab".split())


def _requete(titres: list[str], nombre: int = 4) -> str:
    """Les mots que les titres ont en commun, pour chercher d'autres médias. Trop de mots ne trouvent rien."""
    vus: Counter = Counter()
    premier: dict[str, tuple[int, str]] = {}
    for titre in titres:
        mots = re.findall(r"[^\W_]+", re.sub(r"['’]s\b", "", titre))
        cles = {}
        for rang, m in enumerate(mots):
            k = referentiel.simple(m)
            if len(m) > 3 and not m.isdigit() and k not in _VIDES:
                cles.setdefault(k[:6], (rang, m))
        vus.update(cles.keys())
        for k, v in cles.items():
            premier.setdefault(k, v)
    meilleurs = sorted(vus, key=lambda k: (-vus[k] - (k in _LIEUX), premier[k][0]))[:nombre]
    return " ".join(premier[k][1] for k in sorted(meilleurs, key=lambda k: premier[k][0]))


def _propre(titre: str) -> str:
    titre = re.sub(r"#|\s+", lambda m: "" if m.group() == "#" else " ", titre).strip()
    titre = re.sub(r"^(News|Video_News|Vidéo|Breaking)\s*:\s*-?\s*", "", titre)
    return titre if len(titre) <= 150 else titre[:147].rsplit(" ", 1)[0] + "…"


def _evenement(articles: list[Article]) -> dict:
    titres = [a.titre for a in articles]
    cat = Counter(c for c in map(_categorie, titres) if c).most_common(1)[0][0]
    gravite = referentiel.gravite_fait([(a.domaine, a.titre) for a in articles if medias.compte(a.domaine)])
    effets = Counter(referentiel.effet_titre(t) for t in titres)
    effet = "risque" if gravite >= 2 and effets["risque"] else max(("opportunite", "neutre"), key=lambda e: effets[e])
    centre = _central(articles)
    medias_ = _medias(articles)
    jours = sorted(a.date[:10] for a in articles)
    periode = f"le {jours[0][8:]}/{jours[0][5:7]}" if jours[0] == jours[-1] else \
        f"du {jours[0][8:]}/{jours[0][5:7]} au {jours[-1][8:]}/{jours[-1][5:7]}"
    return {
        "titre": _propre(centre.titre), "resume": f"Fait rapporté par {len(articles)} article{'s' if len(articles) > 1 else ''} {periode}.",
        "categorie": cat, "gravite": gravite, "proximite": referentiel.proximite(titres, cat), "effet": effet,
        "date": jours[0], "articles": [a.id for a in articles],
        "reprises": analyse._reprises([a.id for a in articles], {a.id: a for a in articles}),
        "contradiction": "", "requete_verification": _requete([t for t in titres if referentiel.langue(t) == "en"]),
        "requete_fr": _requete([t for t in titres if _est_francais(t)]), "_articles": articles, "_medias": len(medias_),
        "requetes_autres": {lg: q for lg in ("ar", "so") if (q := _requete([t for t in titres if referentiel.langue(t) == lg], 3))},
        "langues": sorted({referentiel.langue(t) for t in titres}), "vu_le": jours[-1],
    }


def extraire_evenements(articles: list[Article]) -> list[dict]:
    recents = sorted(articles, key=lambda a: (referentiel.categorie(a.titre) is not None, a.date), reverse=True)
    _classer(recents[: config.RAPIDE_MAX_LUS])
    rattrapes = sum(1 for a in articles if _categorie(a.titre) and not referentiel.categorie(a.titre))
    if rattrapes:
        print(f"    Le Classeur a rattrapé {rattrapes} articles que les règles écartaient", flush=True)
    utiles = [a for a in articles if _categorie(a.titre)]
    # Les plus récents d'abord : élargir la période ne doit jamais chasser les nouvelles du jour
    utiles.sort(key=lambda a: (a.date[:10], analyse._pertinence(a)), reverse=True)
    utiles = utiles[: config.RAPIDE_MAX_ARTICLES]
    print(f"    {len(utiles)} articles utiles sur {len(articles)}", flush=True)
    if not utiles:
        return []
    _preparer([a.titre for a in utiles])
    _centrer([a.titre for a in utiles])
    evenements = [_evenement(g) for g in _grouper(utiles)]
    # D'abord les faits repris par plusieurs médias, puis les plus graves ; les brèves isolées ferment la marche
    evenements.sort(key=lambda e: (min(e["_medias"], 3), e["effet"] == "risque", e["gravite"], e["proximite"] == "port"), reverse=True)
    evenements = [e for e in evenements if e["_medias"]][: config.RAPIDE_MAX_EVENEMENTS]
    for e in evenements:
        del e["_medias"]
    return evenements


# --- Confirmation ---------------------------------------------------------------------------

def confirmer(evenement: dict, candidats: list[Article]) -> dict:
    """Un candidat confirme le fait si son titre ressemble, en moyenne, à ceux déjà réunis."""
    connus = evenement["_articles"]
    _preparer([a.titre for a in (*connus, *candidats)])
    _classer(candidats)
    marge = config.MARGE_CONFIRMATION_APPRISE if _modele() else config.MARGE_CONFIRMATION
    retenus = []
    for a, ligne in zip(candidats, _parentes(candidats, connus)):
        proches = sorted(ligne, reverse=True)[:3]
        if _categorie(a.titre) and sum(proches) / len(proches) >= _seuil() + marge:
            retenus.append(a.id)
    return {"confirment": retenus, "contredisent": [], "desaccord": ""}


# --- Rédaction ---------------------------------------------------------------------------------

_TRADUCTEUR = """Tu es traducteur de presse maritime. Traduis chaque titre anglais en bon français, fidèlement : tout le sens, rien de plus.
Lexique : Red Sea = mer Rouge ; Gulf of Aden = golfe d'Aden ; the Gulf = le Golfe ; Caspian = mer Caspienne ;
Bab al-Mandab = Bab el-Mandeb ; Yemen = Yémen ; Jeddah = Djeddah ; strait = détroit ; bulker, bulk carrier = vraquier ;
off = au large de ; seize = s'emparer de ; repel = repousser ; foil = déjouer ; hijack = détourner ; forgo = renoncer à ;
exchange gunfire with = échanger des tirs avec ; shipping = navigation ; expansion = extension ; power link = liaison électrique ; leg = tronçon ; crew = équipage ; receipts = recettes ;
ناقلة = pétrolier ; سفينة = navire ; زورق = embarcation ; هيئة بحرية بريطانية = l'agence britannique UKMTO ; إطلاق نار = tirs ; حصار = blocus.
Exemples :
Houthis Claim Strikes on Jeddah Port -> Les Houthis revendiquent des frappes sur le port de Djeddah
Somali pirates briefly seize cargo ship -> Des pirates somaliens s'emparent brièvement d'un cargo
"titres" : les traductions, dans l'ordre."""

_REDACTEUR = f"""Tu écris en français pour la direction du {config.PORT}. N'utilise que les faits numérotés : aucun
lieu, nombre ou cause ajoutés. Phrases courtes et claires.
"synthese" : 2 ou 3 phrases qui reprennent les faits les plus graves, sans les relier entre eux, sans cause ni conséquence,
et en disant s'ils sont confirmés. Ne parle pas du score."""


def _schema(champ: str, type_: dict) -> dict:
    return {"type": "object", "properties": {champ: type_}, "required": [champ], "additionalProperties": False}


# Noms qui changent d'une langue à l'autre : français -> débuts de mots anglais qui les justifient
_EQUIVALENTS = {
    "rouge": ("red",), "mer": ("sea",), "golfe": ("gulf",), "etats": ("us", "u", "united", "america", "washington"), "djeddah": ("jeddah",),
    "unis": ("us", "u", "united", "uae", "america", "washington"), "etats-unis": ("us", "u", "united", "america", "washington"),
    "arabie": ("saudi",), "saoudite": ("saudi",), "emirats": ("uae", "emirates"), "royaume": ("uk", "britain", "british"),
    "royaume-uni": ("uk", "britain", "british"), "uni": ("uk", "united"), "britannique": ("uk", "raf"), "fonds": ("fund",), "banque": ("bank",),
    "erythree": ("eritrea",), "mandeb": ("mandab",), "onu": ("un", "guterres"), "est": ("east",), "nord": ("north",), "sud": ("south",),
    "corne": ("horn",), "allemagne": ("german",), "union": ("eu",), "europeenne": ("eu",), "bourse": ("market",), "sanaa": ("sana",),
}
_ANGLAIS = set("the and with strait bulker shipping seize seized ship from near into after off".split())


def _fidele(original: str, traduction: str) -> bool:
    """Écarte une traduction qui ajoute un nom ou un nombre, en perd la moitié, ou reste en partie en anglais."""
    mots_o = re.findall(r"[a-z]+|\d+", referentiel.simple(original))
    mots_t = re.findall(r"[a-z]+|\d+", referentiel.simple(traduction))
    if len(mots_t) < 0.6 * len(mots_o) or set(mots_t) & _ANGLAIS or not {m for m in mots_t if m.isdigit()} <= set(mots_o):
        return False
    for nom in re.findall(r"(?<=[\s'’(-])[A-ZÉÈÀÎ][\wéèêàçïôûî]+", traduction):
        k = referentiel.simple(nom)
        if not any(m.startswith(d) if len(d) > 2 else m == d for m in mots_o for d in (k[:3], *_EQUIVALENTS.get(k, ()))):
            return False
    return True


def _meme_sens(original: str, traduction: str) -> bool:
    """Pour l'arabe et le somali : les deux titres doivent dire la même chose d'après le modèle d'empreintes, multilingue."""
    if _lexical or len(traduction) < 12 or referentiel.langue(traduction) != "fr":
        return False
    _preparer([original, traduction])
    return not _lexical and float(np.dot(_vecteurs[original], _vecteurs[traduction])) >= config.SEUIL_TRADUCTION


def _traduire(evenements: list[dict]) -> None:
    """Met en français les autres titres. Une traduction douteuse est refusée : mieux vaut le titre d'origine qu'un faux."""
    anglais = [e for e in evenements if not _est_francais(e["titre"])]
    if not anglais:
        return
    n = len(anglais)
    sortie = analyse._appel_json("Traduction", _TRADUCTEUR, "\n".join(f"{k}. {e['titre']}" for k, e in enumerate(anglais, 1)),
                                 _schema("titres", {"type": "array", "minItems": n, "maxItems": n, "items": {"type": "string"}}), "", "")
    for ev, fr in zip(anglais, sortie["titres"]):
        fr = re.sub(r"^\d+\.\s*", "", fr.strip()).rstrip(".")
        fr = re.sub(r"\bYemen\b", "Yémen", re.sub(r"\bde Yémen\b|\bde Yemen\b", "du Yémen", fr))
        fidele = _fidele if referentiel.langue(ev["titre"]) == "en" else _meme_sens
        if fidele(ev["titre"], fr):
            ev.update(titre_original=ev["titre"], titre=fr[:1].upper() + fr[1:])
        else:
            print(f"    Traduction refusée : {fr}", flush=True)


_NOMS_PERMIS = set("""djibouti mer rouge golfe aden bab el mandeb al yemen houthi houthis ethiopie somalie suez doraleh afrique
corne le la les un une des ce cette ces il elle ils elles en pour selon plusieurs dans sur port direction navires deux trois
aucun cela leur l d a au aux toutefois mais par ailleurs enfin""".split())


def _sans_invention(texte: str, faits: str) -> str:
    """Retire les phrases qui citent un nom propre ou un nombre absent des faits fournis au modèle."""
    connus = set(re.findall(r"[a-z]+|\d+", referentiel.simple(faits))) | _NOMS_PERMIS
    gardees = []
    for phrase in re.split(r"(?<=[.!?])\s+", texte.strip()):
        suspects = re.findall(r"\d+", phrase) + re.findall(r"(?<=[\s'’(-])[A-ZÉÈÀ][\wéèêàçïôû]+", phrase)
        if all(referentiel.simple(s).rstrip("s") in connus or referentiel.simple(s) in connus for s in suspects):
            gardees.append(phrase)
        elif phrase:
            print(f"    Phrase écartée (élément absent des sources) : {phrase}", flush=True)
    return " ".join(gardees)


def _bilan(evenements: list[dict], scores: dict) -> str:
    n = sum(ev["statut"] == "confirme" for ev in evenements)
    faits = {0: "aucun fait n'est confirmé", 1: "un seul fait est confirmé"}.get(n, f"{n} faits sont confirmés")
    return (f"Le score de risque est de {str(scores['global']).replace('.', ',')} sur 100. Sur {len(evenements)} faits relevés, "
            f"{faits} par au moins {config.MIN_SOURCES} médias indépendants.")


def rediger(evenements: list[dict], scores: dict) -> dict:
    """Les deux seuls appels au modèle de langue. S'ils échouent, le rapport reste complet, sans phrase de synthèse."""
    ordre = sorted(evenements, key=lambda e: (e["statut"] != "non_confirme", e.get("poids", 0), e["gravite"], e["nb_sources"]), reverse=True)
    # Ceux que les pages montrent en premier : surtout des risques, et une ou deux bonnes nouvelles
    bonnes = [e for e in ordre if e["effet"] == "opportunite" and e["statut"] != "non_confirme"][:2]
    choisis = [e for e in ordre if e not in bonnes][: config.RAPIDE_MAX_REDACTION - len(bonnes)] + bonnes
    libelles = {"confirme": "confirmé", "partiel": "en partie confirmé", "contradictoire": "contesté", "non_confirme": "non confirmé"}
    synthese = ""
    if choisis:
        try:
            _traduire(choisis)
            faits = "\n".join(f"{k}. {e['titre']} ({libelles[e['statut']]}, {e['effet']}, gravité {e['gravite']} sur 5)"
                              for k, e in enumerate(choisis, 1))
            sortie = analyse._appel_json("Synthèse", _REDACTEUR, f"Faits :\n{faits}", _schema("synthese", {"type": "string"}), "", "")
            synthese = _sans_invention(sortie["synthese"], faits + " " + " ".join(e.get("titre_original", "") for e in choisis))
        except (analyse.ErreurModele, json.JSONDecodeError, KeyError) as exc:
            print(f"    Synthèse non rédigée : {analyse.message_erreur(exc)}", flush=True)
            analyse.AVERTISSEMENTS.append("Le modèle n'a pas pu rédiger la synthèse : les faits et le score restent valables.")
    for ev in evenements:
        ev.pop("_articles", None)
    risques = [e for e in ordre if e["effet"] == "risque" and e["statut"] != "non_confirme"]
    return {
        "synthese": f"{synthese} {_bilan(evenements, scores)}".strip(),
        "vigilance": [f"{e['titre']} ({libelles[e['statut']]}, {e['nb_sources']} médias)" for e in risques[:4]]
                     or ["Aucun risque corroboré par plusieurs médias sur la période."],
        "recommandations": [f"{m['service']} : {m['mesure']}" for m in referentiel.mesures(evenements)[:6]]
                           or ["Maintenir la veille habituelle."],
    }
