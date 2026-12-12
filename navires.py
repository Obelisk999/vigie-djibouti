"""Les navires au port de Djibouti, en ce moment.

Deux pages publiques et gratuites, sans clé :
  - Maritime Optima : les navires présents au port (positions AIS), avec leur type et leur heure d'arrivée ;
  - SGTD, l'exploitant du terminal à conteneurs de Doraleh : les arrivées annoncées cette semaine.

Le relevé est gardé 15 minutes dans un fichier, pour ne pas solliciter ces sites à chaque visite.

    python navires.py
"""

from __future__ import annotations

import html
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

AU_PORT = "https://maritimeoptima.com/public/ports/pages/DJJIB"
ATTENDUS = "https://www.sgtd-terminal.com/vessel-movements/"
DUREE_CACHE_S = 15 * 60
DJIBOUTI = timezone(timedelta(hours=3))
_ENTETES = {"User-Agent": "Mozilla/5.0 (compatible; port-watch/1.0)"}

# Début du type anglais -> (famille, nom affiché)
_TYPES = [
    (r"container", "conteneurs", "Porte-conteneurs"),
    (r"bulk", "vrac", "Vraquier"),
    (r"tanker|\boil\b|chemical|lng|lpg|gas", "petrole", "Pétrolier"),
    (r"ro-?ro|vehicle|car carrier", "roulier", "Roulier"),
    (r"livestock", "divers", "Bétaillère"),
    (r"general cargo|multi-?purpose|cargo", "divers", "Cargo polyvalent"),
    (r"passenger|cruise|ferry", "autre", "Navire à passagers"),
    (r"tug|supply|offshore|research|naval|warship|patrol", "autre", "Navire de service"),
]
_COMPAGNIES = {"ESL": "Ethiopian Shipping Lines", "CMA": "CMA CGM", "COS": "COSCO", "PIL": "Pacific International Lines"}


def _lignes(page: str) -> list[list[str]]:
    """Les lignes de tableau d'une page : le texte de chaque case."""
    return [[" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", ligne)]
            for ligne in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", page)]


def _page(url: str) -> str:
    r = requests.get(url, headers=_ENTETES, timeout=20)
    r.raise_for_status()
    r.encoding = "utf-8"
    return r.text


def _type(texte: str) -> tuple[str, str]:
    for motif, famille, nom in _TYPES:
        if re.search(motif, texte.lower()):
            return famille, nom
    return "autre", "Navire"


def lire_presents(page: str) -> tuple[list[dict], int]:
    navires = []
    for cases in _lignes(page):
        if len(cases) != 3:
            continue
        try:
            arrivee = datetime.strptime(cases[2], "%a, %d %b %Y %H:%M:%S UTC").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        famille, nom_type = _type(cases[1])
        navires.append({"nom": cases[0].upper(), "famille": famille, "type": nom_type, "arrivee": arrivee.isoformat()})
    total = re.search(r"Vessels in port:</dt>\s*<dd>\s*(\d+)", page)
    if not navires and not total:
        raise ValueError("page de Maritime Optima illisible")
    return navires, max(int(total.group(1)) if total else 0, len(navires))


def lire_attendus(page: str) -> list[dict]:
    navires = []
    for cases in _lignes(page):
        if len(cases) != 4:
            continue
        try:
            arrivee = datetime.strptime(cases[2], "%d.%m.%Y - %I.%M %p").replace(tzinfo=DJIBOUTI)
        except ValueError:
            continue
        navires.append({"nom": cases[0].upper(), "compagnie": _COMPAGNIES.get(cases[3], ""), "arrivee": arrivee.isoformat()})
    if not navires:
        raise ValueError("page de SGTD illisible")
    return navires


def relever() -> dict:
    r = {"releve": datetime.now(timezone.utc).isoformat(timespec="seconds"), "presents": [], "total": 0, "attendus": [], "erreurs": []}
    try:
        r["presents"], r["total"] = lire_presents(_page(AU_PORT))
    except (requests.RequestException, ValueError) as exc:
        r["erreurs"].append(f"Maritime Optima : {type(exc).__name__}")
    try:
        r["attendus"] = lire_attendus(_page(ATTENDUS))
    except (requests.RequestException, ValueError) as exc:
        r["erreurs"].append(f"SGTD : {type(exc).__name__}")
    return r


def charger(cache: Path) -> dict:
    """Le dernier relevé s'il a moins de 15 minutes, sinon un nouveau. Hors connexion : le dernier connu, s'il existe."""
    try:
        ancien = json.loads(cache.read_text(encoding="utf-8"))
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(ancien["releve"])).total_seconds()
    except (OSError, ValueError, KeyError):
        ancien, age = None, None
    if ancien and 0 <= age < DUREE_CACHE_S:
        return ancien
    neuf = relever()
    if not neuf["presents"] and ancien and ancien["presents"]:
        return {**ancien, "ancien": True}
    if neuf["presents"]:
        cache.write_text(json.dumps(neuf, ensure_ascii=False, indent=1), encoding="utf-8")
    return neuf


def _heure(quand: datetime) -> str:
    return quand.strftime("%H h %M").replace(" 00", "").lstrip("0") or "0 h"


def presenter(r: dict, maintenant: datetime | None = None) -> dict:
    """Le relevé, prêt à afficher : heures de Djibouti, durées, et tri entre navires présents, annoncés et attendus."""
    maintenant = (maintenant or datetime.now(timezone.utc)).astimezone(DJIBOUTI)
    a_doraleh = {n["nom"] for n in r["attendus"]}
    compagnies = {n["nom"]: n["compagnie"] for n in r["attendus"]}
    presents = []
    for n in sorted(r["presents"], key=lambda n: n["arrivee"], reverse=True):
        quand = datetime.fromisoformat(n["arrivee"]).astimezone(DJIBOUTI)
        jours = (maintenant.date() - quand.date()).days
        depuis = f"arrivé aujourd'hui à {_heure(quand)}" if jours <= 0 else "arrivé hier" if jours == 1 else f"arrivé il y a {jours} jours"
        presents.append({**n, "depuis": depuis, "jours": max(0, jours), "compagnie": compagnies.get(n["nom"], ""),
                         "sgtd": n["nom"] in a_doraleh})
    noms = {n["nom"] for n in presents}
    attendus, annonces = [], []
    for n in r["attendus"]:
        quand = datetime.fromisoformat(n["arrivee"]).astimezone(DJIBOUTI)
        ecart = quand - maintenant
        if n["nom"] in noms or ecart < -timedelta(hours=36):
            continue
        jour = {0: "aujourd'hui", 1: "demain", -1: "hier"}.get((quand.date() - maintenant.date()).days, f"le {quand:%d/%m}")
        (attendus if ecart > timedelta(0) else annonces).append({**n, "quand": f"{jour} à {_heure(quand)}"})
    releve = datetime.fromisoformat(r["releve"]).astimezone(DJIBOUTI)
    return {"presents": presents, "total": r["total"], "sans_nom": max(0, r["total"] - len(presents)), "attendus": attendus, "annonces": annonces,
            "releve": f"{releve:%d/%m/%Y} à {_heure(releve)}", "ancien": bool(r.get("ancien")), "erreurs": r["erreurs"]}


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    p = presenter(relever())
    print(f"{p['total']} navires au port, relevé le {p['releve']} (heure de Djibouti)")
    for n in p["presents"]:
        print(f"  {n['nom']:<22} {n['type']:<18} {n['depuis']}")
    for titre, cle in (("Attendus", "attendus"), ("Annoncés, présence à confirmer", "annonces")):
        for n in p[cle]:
            print(f"  {titre} : {n['nom']}, {n['quand']} {n['compagnie']}")
    print(*p["erreurs"], sep="\n")
