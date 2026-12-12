"""Trafic maritime mesuré : PortWatch (FMI) compte chaque jour les navires, grâce à leurs signaux AIS reçus par satellite.

La presse dit ce qui se passe, PortWatch montre si les navires passent encore. Les deux sources restent séparées :
PortWatch n'est pas un média et ne compte pas dans la règle des 5 sources.

    python portwatch.py        affiche le trafic actuel
"""

from __future__ import annotations

import re
import time
import unicodedata
from datetime import date, timedelta

import requests

import config

BASE = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
PAGE = "https://portwatch.imf.org"
DEBUT = date(2023, 1, 1)
FIN_AVANT_CRISE = date(2023, 10, 31)   # les attaques contre les navires en mer Rouge commencent en novembre 2023

# Lieux suivis : service PortWatch, identifiant, colonne, domaine du score, proximité du port
LIEUX = [
    {"cle": "djibouti", "nom": "Port de Djibouti", "ou": "au port de Djibouti", "unite": "navires accostent par jour",
     "table": "Daily_Ports_Data", "id": "port294", "champ": "portcalls", "categorie": "operations_portuaires", "proximite": "port"},
    {"cle": "bab", "nom": "Détroit de Bab el-Mandeb", "ou": "à Bab el-Mandeb", "unite": "navires passent par jour",
     "table": "Daily_Chokepoints_Data", "id": "chokepoint4", "champ": "n_total", "categorie": "securite_maritime", "proximite": "zone"},
    {"cle": "suez", "nom": "Canal de Suez", "ou": "au canal de Suez", "unite": "navires passent par jour",
     "table": "Daily_Chokepoints_Data", "id": "chokepoint1", "champ": "n_total", "categorie": "commerce_fret", "proximite": "regional"},
    {"cle": "cap", "nom": "Cap de Bonne-Espérance", "ou": "au cap de Bonne-Espérance", "unite": "navires passent par jour",
     "table": "Daily_Chokepoints_Data", "id": "chokepoint7", "champ": "n_total", "categorie": None, "proximite": None},
]

CHUTE_MIN = 20                                          # % sous le mois d'avant : en deçà, c'est une variation ordinaire
GRAVITES = ((75, 5), (50, 4), (35, 3), (CHUTE_MIN, 2))  # chute en % -> gravité sur 5
AGE_MAX_JOURS = 21                                      # au-delà, la mesure est trop vieille pour peser dans le score

MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")


# --- Lecture ---------------------------------------------------------------------

def _pages(lieu: dict) -> list[tuple[date, int]]:
    points, decalage = [], 0
    while True:
        params = {
            "f": "json", "returnGeometry": "false", "orderByFields": "date", "resultOffset": decalage, "resultRecordCount": 1000,
            "where": f"portid='{lieu['id']}' AND date >= DATE '{DEBUT}'", "outFields": f"date,{lieu['champ']}",
        }
        r = requests.get(f"{BASE}/{lieu['table']}/FeatureServer/0/query", params=params, timeout=30)
        r.raise_for_status()
        d = r.json()
        if "error" in d:
            raise ValueError(d["error"].get("message", "réponse illisible"))
        lot = [f["attributes"] for f in d.get("features", [])]
        points += [(date.fromisoformat(str(x["date"])[:10]), x[lieu["champ"]] or 0) for x in lot]
        if len(lot) < 1000:
            return sorted(dict(points).items())
        decalage += len(lot)


def _lire(lieu: dict) -> list[tuple[date, int]]:
    for essai in range(3):
        try:
            return _pages(lieu)
        except (requests.RequestException, ValueError, KeyError):
            if essai == 2:
                raise
            time.sleep(2 * (essai + 1))
    return []


# --- Calcul -----------------------------------------------------------------------

def _moyenne(valeurs: list) -> float:
    return sum(valeurs) / len(valeurs) if valeurs else 0.0


def nombre(v: float) -> str:
    return f"{v:.1f}".replace(".", ",") if v < 10 else f"{v:.0f}"


def jour(d: date) -> str:
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"


def _ecart(v: float, base: float) -> int:
    return round(100 * (v - base) / base) if base else 0


def _gravite(chute: int) -> int:
    return next((g for seuil, g in GRAVITES if chute >= seuil), 1)


def prevoir(n: list[int]) -> dict:
    """La semaine prochaine, si rien ne change : la moyenne des 4 dernières semaines, et l'intervalle où 8 semaines sur 10 sont tombées.

    Nous avons entraîné des modèles plus savants (livrables/3_Modeles) : ils ne font pas mieux que cette moyenne, donc on garde la moyenne.
    `surprise` dit si la semaine qui vient de finir est sortie de l'intervalle annoncé avant elle."""
    ecarts = []
    for i in range(len(n) - 365, len(n) - 6):      # un an de prévisions refaites, chacune sans regarder la suite
        ecarts.append(_moyenne(n[i:i + 7]) - _moyenne(n[i - 28:i]))
    ecarts.sort()
    bas, haut = ecarts[len(ecarts) // 10], ecarts[-len(ecarts) // 10]
    base, veille, recent = _moyenne(n[-28:]), _moyenne(n[-35:-7]), _moyenne(n[-7:])
    surprise = "bas" if recent < veille + bas else "haut" if recent > veille + haut else ""
    return {"valeur": round(base, 1), "bas": round(max(0.0, base + bas), 1), "haut": round(base + haut, 1), "surprise": surprise,
            "valeur_txt": nombre(base), "bas_txt": nombre(max(0.0, base + bas)), "haut_txt": nombre(base + haut)}


def analyser(lieu: dict, points: list[tuple[date, int]], aujourd_hui: date | None = None) -> dict:
    """Compare les 7 derniers jours au mois d'avant, à l'an dernier et à 2023, avant la crise en mer Rouge."""
    jours, n = [p[0] for p in points], [p[1] for p in points]
    if len(n) < 400:
        raise ValueError("historique trop court")
    fin = jours[-1]
    recent, mois = _moyenne(n[-7:]), _moyenne(n[-35:-7])
    an = _moyenne([v for j, v in points if fin - timedelta(days=391) < j <= fin - timedelta(days=364)])
    avant = _moyenne([v for j, v in points if j <= FIN_AVANT_CRISE])
    # Une semaine n'est anormale que si elle sort aussi de ce qu'on a vu toute l'année
    annee = sorted(_moyenne(n[i - 7:i]) for i in range(len(n) - 372, len(n) - 6))
    bas, haut = annee[len(annee) // 10], annee[-len(annee) // 10]
    variation = _ecart(recent, mois)
    sens = "baisse" if variation <= -CHUTE_MIN and recent <= bas else "hausse" if variation >= CHUTE_MIN and recent >= haut else "stable"
    semaines = [[jours[i - 1].isoformat(), round(_moyenne(n[i - 7:i]), 1)] for i in range(len(n), 6, -7)][::-1]
    attendu = prevoir(n)
    releve = {
        **{k: lieu[k] for k in ("cle", "nom", "ou", "unite", "categorie", "proximite")},
        "fin": fin.isoformat(), "fin_txt": jour(fin), "sens": sens, "variation": variation, "variation_txt": f"{variation:+d} %".replace("-", "−"),
        "recent": round(recent, 1), "mois": round(mois, 1), "an": round(an, 1), "avant": round(avant, 1),
        "recent_txt": nombre(recent), "mois_txt": nombre(mois), "an_txt": nombre(an), "avant_txt": nombre(avant),
        "variation_avant": _ecart(recent, avant), "semaines": semaines, "gravite": None, "poids": 0.0,
        "prevision": attendu,
    }
    age = ((aujourd_hui or date.today()) - fin).days
    if sens == "baisse" and lieu["categorie"] and age <= AGE_MAX_JOURS:
        releve["gravite"] = _gravite(-variation)
        releve["poids"] = round(releve["gravite"] / 5 * config.POIDS_PROXIMITE[lieu["proximite"]], 3)
    releve["constat"] = {
        "baisse": f"En chute : {variation:+d} % par rapport au mois d'avant.".replace("-", "−"),
        "hausse": f"En hausse : {variation:+d} % par rapport au mois d'avant.",
        "stable": "Comme le mois d'avant." if abs(variation) < 5 else f"Variation ordinaire : {variation:+d} % en un mois.".replace("-", "−"),
    }[sens]
    return releve


def _titre(par_cle: dict) -> str:
    bab, dj = par_cle.get("bab"), par_cle.get("djibouti")
    if bab and bab["sens"] == "baisse":
        return "Moins de navires passent le détroit"
    if dj and dj["sens"] == "baisse":
        return "Moins de navires accostent à Djibouti"
    if bab and bab["sens"] == "hausse":
        return "Plus de navires passent le détroit"
    return "Les navires passent toujours"


def _phrase(lieux: list[dict]) -> str:
    """La phrase ajoutée à la synthèse. Elle est calculée : le modèle de langue n'y touche pas."""
    par_cle = {x["cle"]: x for x in lieux}
    morceaux = [f"{x['recent_txt']} {x['unite']} {x['ou']} (au {x['fin_txt']})" for x in (par_cle.get("bab"), par_cle.get("djibouti")) if x]
    if not morceaux:
        return ""
    chutes = [x["ou"] for x in lieux if x["sens"] == "baisse" and x["categorie"]]
    conclusion = f"Le trafic chute {' et '.join(chutes)}." if chutes else "Le trafic ne chute pas par rapport au mois d'avant."
    return f"Selon les mesures de PortWatch (FMI), {' et '.join(morceaux)}. {conclusion}"


def relever() -> dict:
    """Le trafic des lieux suivis. Une panne de PortWatch n'empêche jamais l'analyse de la presse."""
    lieux, erreurs = [], []
    for lieu in LIEUX:
        try:
            x = analyser(lieu, _lire(lieu))
        except (requests.RequestException, ValueError, KeyError) as exc:
            erreurs.append(lieu["nom"])
            print(f"  PortWatch  {lieu['nom']:<34} indisponible ({type(exc).__name__})", flush=True)
            continue
        lieux.append(x)
        print(f"  PortWatch  {lieu['nom']:<34} {x['recent_txt']:>4} navires par jour, {x['variation_txt']} en un mois", flush=True)
    return {
        "lieux": lieux, "erreurs": erreurs, "titre": _titre({x["cle"]: x for x in lieux}), "phrase": _phrase(lieux),
        "fin_txt": jour(date.fromisoformat(max(x["fin"] for x in lieux))) if lieux else "", "source": PAGE,
    }


# --- La presse face aux mesures -----------------------------------------------------

def _simple(texte: str) -> str:
    t = unicodedata.normalize("NFD", texte.lower())
    return "".join(c if c.isalnum() else " " for c in t if not unicodedata.combining(c))


def _lieu_cite(ev: dict) -> str | None:
    """Le lieu suivi par PortWatch dont parle le titre d'un fait."""
    t = _simple(f"{ev.get('titre', '')} {ev.get('titre_original', '')}")
    if re.search(r"\bman?d[ae]b\b", t):
        return "bab"
    if re.search(r"\bsuez\b", t):
        return "suez"
    if re.search(r"\bbonne esperance\b|\bgood hope\b", t):
        return "cap"
    if ev.get("effet") == "risque" and re.search(r"\bport de djibouti\b|\bdjibouti port\b|\bport of djibouti\b|\bdoraleh\b", t):
        return "djibouti"
    return None


def confronter(evenements: list[dict], trafic: dict) -> None:
    """Ajoute à chaque fait qui parle d'un lieu suivi ce que PortWatch y mesure."""
    par_cle = {x["cle"]: x for x in trafic.get("lieux", [])}
    for ev in evenements:
        x = par_cle.get(_lieu_cite(ev) or "")
        if not x:
            continue
        passe = f"{x['recent_txt']} {x['unite']} {x['ou']}"
        if ev.get("date", "")[:10] > x["fin"]:
            verdict, texte = "attente", f"{passe}, contre {x['an_txt']} il y a un an. Le comptage s'arrête au {x['fin_txt']}, avant ce fait."
        elif x["sens"] == "stable":
            verdict, texte = "stable", f"{passe}, contre {x['mois_txt']} le mois d'avant : pas de changement net."
        else:
            verdict, texte = x["sens"], f"{passe}, contre {x['mois_txt']} le mois d'avant : la {x['sens']} est nette."
        ev["trafic"] = {"cle": x["cle"], "nom": x["nom"], "verdict": verdict, "texte": texte[0].upper() + texte[1:]}


if __name__ == "__main__":
    t = relever()
    print(f"\n{t['titre']}\n{t['phrase']}")
