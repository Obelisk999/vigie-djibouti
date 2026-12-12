"""Rejouer la crise de 2023 : l'agent aurait-il donné l'alerte à temps ?

On lui donne la presse d'octobre 2023 à février 2024, une semaine à la fois, sans jamais lui montrer la suite. On compare
ensuite le niveau qu'il calcule au nombre de navires réellement passés à Bab el-Mandeb (PortWatch, FMI).

    python rejeu.py --collecter    télécharge la presse de l'époque (environ 6 minutes, à faire une seule fois)
    python rejeu.py                rejoue les semaines et écrit rejeu/resultats.json

Deux périodes témoins mesurent les fausses alertes (option --periode) :
    temoin_2022   octobre à décembre 2022 : avant la crise, le trafic est normal ;
    crise_2026    octobre et novembre 2026 : la crise dure, le trafic reste bas mais stable.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date, timedelta
from pathlib import Path

import collecte
import config

RACINE = Path(__file__).resolve().parent / "rejeu"
PERIODES = {"2023": (RACINE, date(2023, 10, 2), 19),
            "temoin_2022": (RACINE / "temoin_2022", date(2022, 10, 3), 10),
            "crise_2026": (RACINE / "crise_2026", date(2026, 9, 28), 10)}
DOSSIER, PREMIER_LUNDI, NB_SEMAINES = PERIODES["2023"]


def choisir(periode: str) -> None:
    global DOSSIER, PREMIER_LUNDI, NB_SEMAINES
    DOSSIER, PREMIER_LUNDI, NB_SEMAINES = PERIODES[periode]


def semaines() -> list[tuple[date, date]]:
    return [(PREMIER_LUNDI + timedelta(7 * k), PREMIER_LUNDI + timedelta(7 * k + 7)) for k in range(NB_SEMAINES)]


def collecter() -> None:
    DOSSIER.mkdir(exist_ok=True)
    for debut, fin in semaines():
        fichier = DOSSIER / f"{debut}.json"
        if fichier.exists():
            continue
        bruts = []
        for langue in ("fr", "en"):
            for q in config.REQUETES[langue]:
                for essai in range(2):
                    trouves = collecte._securise(f"{debut} [{langue}] {q}", collecte.google_news, q, langue, 7, (debut, fin))
                    if trouves:
                        break
                    time.sleep(3)
                bruts += trouves
                time.sleep(0.4)
        articles = collecte.dedoublonner(bruts)
        for i, a in enumerate(articles):
            a.id = i
        fichier.write_text(json.dumps([a.to_dict() for a in articles], ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"== {debut} : {len(articles)} articles", flush=True)


# --- Rejouer -------------------------------------------------------------------------------

def _trafic_de_lepoque() -> dict[date, float]:
    """Navires par jour à Bab el-Mandeb, en moyenne sur chaque semaine rejouée. N'est PAS montré à l'agent."""
    import portwatch
    portwatch.DEBUT = PREMIER_LUNDI - timedelta(days=60)
    points = dict(portwatch._lire(next(l for l in portwatch.LIEUX if l["cle"] == "bab")))
    moyenne = lambda a, b: round(sum(v for j, v in points.items() if a <= j < b) / max(1, sum(a <= j < b for j in points)), 1)
    return {debut: moyenne(debut, fin) for debut, fin in semaines()}


def rejouer() -> dict:
    import rapide
    import score
    import verification
    from collecte import Article

    trafic, resultats = _trafic_de_lepoque(), []
    for debut, fin in semaines():
        articles = [Article(**a) for a in json.loads((DOSSIER / f"{debut}.json").read_text(encoding="utf-8"))]
        rapide._sujets.clear()
        evenements = rapide.extraire_evenements(articles)
        verification.evaluer(evenements, {a.id: a for a in articles})
        s = score.calculer(evenements, jour=fin - timedelta(days=1))
        for ev in evenements:
            ev.pop("_articles", None)
        forts = sorted(evenements, key=lambda e: (e["poids"], e["nb_sources"]), reverse=True)[:4]
        resultats.append({"debut": debut.isoformat(), "fin": (fin - timedelta(days=1)).isoformat(), "articles": len(articles),
                          "medias": len({a.domaine for a in articles}), "faits": len(evenements), "confirmes": sum(e["statut"] == "confirme" for e in evenements),
                          "score": s["global"], "niveau": s["niveau"], "fourchette": s["fourchette"], "navires": trafic[debut],
                          "principaux": [{k: e[k] for k in ("titre", "nb_sources", "statut", "gravite", "categorie", "effet", "poids")} for e in forts]})
        x = resultats[-1]
        print(f"{debut}  {x['articles']:>3} articles  {x['score']:>5} {x['niveau']:<7} {x['navires']:>5} navires/j  {forts[0]['titre'][:70] if forts else ''}", flush=True)
    sortie = {"lieu": "Bab el-Mandeb", "semaines": resultats}
    (DOSSIER / "resultats.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    return sortie


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--collecter", action="store_true")
    p.add_argument("--periode", choices=list(PERIODES), default="2023")
    arguments = p.parse_args()
    choisir(arguments.periode)
    if arguments.collecter:
        collecter()
    rejouer()
