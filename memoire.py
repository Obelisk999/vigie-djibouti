"""La mémoire de l'agent : les faits déjà vérifiés, et ceux qu'un humain a écartés.

Sans mémoire, une analyse sur 7 jours oublie une crise commencée il y a 10 jours et le niveau change avec la période choisie.
Avec elle, un fait corroboré continue de compter, de moins en moins, jusqu'à ce qu'il s'efface (demi-vie de 7 jours).
Un fait retrouvé dans la nouvelle analyse n'est compté qu'une fois, avec tous les médias qui l'ont rapporté.

    python memoire.py        affiche ce dont l'agent se souvient
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import config

FICHIER = Path(__file__).resolve().parent / "rapports" / "memoire.json"
JOURS = 30             # au-delà, un fait ne pèse presque plus rien
MEDIAS_MIN = 3         # une rumeur ne se garde pas en mémoire
TITRES_MAX = 8
MEME_FAIT = 0.40       # plus exigeant que le regroupement : les dates ne sont pas comparées


def charger() -> dict:
    try:
        m = json.loads(FICHIER.read_text(encoding="utf-8"))
        return {"faits": m.get("faits", []), "refuses": m.get("refuses", [])}
    except (OSError, json.JSONDecodeError):
        return {"faits": [], "refuses": []}


def sauver(m: dict) -> None:
    FICHIER.parent.mkdir(exist_ok=True)
    FICHIER.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def _titres(ev: dict, par_id: dict) -> list[str]:
    vus = dict.fromkeys([ev.get("titre_original") or ev["titre"], *(par_id[i].titre for i in ev["articles"] if i in par_id)])
    return list(vus)[:TITRES_MAX]


def _ressemblance(a: list[str], b: list[str]) -> float:
    """La probabilité moyenne des trois meilleures paires de titres."""
    import rapide
    article = lambda t: SimpleNamespace(titre=t, date="2026-01-01", domaine="")
    S = rapide._parentes([article(t) for t in a], [article(t) for t in b]).ravel()
    meilleures = sorted(S, reverse=True)[: 3 if S.size >= 3 else S.size]
    return float(sum(meilleures) / len(meilleures)) if len(meilleures) else 0.0


def _retrouver(titres: list[str], categorie: str, faits: list[dict]) -> dict | None:
    """Le fait en mémoire qui raconte la même chose, s'il existe."""
    notes = [(_ressemblance(titres, f["titres"]), k) for k, f in enumerate(faits) if f["categorie"] == categorie]
    note, k = max(notes, default=(0.0, -1))
    return faits[k] if note >= MEME_FAIT else None


def rappeler(evenements: list[dict], par_id: dict, jour: date) -> list[dict]:
    """Complète les faits du jour avec la mémoire. Renvoie les faits anciens qui comptent encore."""
    import rapide
    m = charger()
    limite = (jour - timedelta(days=JOURS)).isoformat()
    faits = [f for f in m["faits"] if limite <= f["vu_le"] <= jour.isoformat()]
    if not faits and not m["refuses"]:
        return []
    tous = [t for f in (*faits, *m["refuses"]) for t in f["titres"]] + [t for ev in evenements for t in _titres(ev, par_id)]
    rapide._preparer(tous)
    if rapide._lexical:
        return []       # sans modèle d'empreintes, on ne sait pas reconnaître un fait : mieux vaut ne rien ajouter
    if not rapide._centres:
        rapide._centrer(tous)   # avec Gemini ou Claude, le regroupement n'est pas passé par rapide.py
    retrouves = set()
    for ev in evenements:
        titres = _titres(ev, par_id)
        if _retrouver(titres, ev["categorie"], m["refuses"]):
            ev.update(effet="neutre", gravite=1, ecarte="Écarté par un responsable lors d'une analyse précédente.")
            continue
        f = _retrouver(titres, ev["categorie"], faits)
        if f:
            ev["en_memoire"] = f["cle"]
            ev["sources_memoire"] = f["sources"]
            ev["vu_memoire"], ev["depuis"] = f["vu_le"], f["date"]
            retrouves.add(f["cle"])
    return [{**f, "articles": [], "nb_sources": len(f["sources"]), "souvenir": True} for f in faits
            if f["cle"] not in retrouves and f["effet"] == "risque" and len(f["sources"]) >= MEDIAS_MIN]


def retenir(evenements: list[dict], par_id: dict, jour: date, analyse: str) -> None:
    """Range les faits corroborés de cette analyse."""
    m = charger()
    par_cle = {f["cle"]: f for f in m["faits"]}
    for n, ev in enumerate(evenements):
        if len(ev.get("sources", [])) < MEDIAS_MIN or ev.get("ecarte"):
            continue
        cle = ev.get("en_memoire") or f"{analyse}-{n}"
        ancien = par_cle.get(cle, {})
        par_cle[cle] = {
            "cle": cle, "analyse": analyse, **{k: ev[k] for k in ("titre", "categorie", "proximite", "effet")},
            "gravite": max(ev["gravite"], ancien.get("gravite", 0)), "contradiction": ev.get("contradiction", ""),
            "date": min(ev["date"][:10], ancien.get("date", "9")), "vu_le": max(ev["vu_le"], ancien.get("vu_le", "")),
            "sources": list(dict.fromkeys([*ev["sources"], *ancien.get("sources", [])])),
            "titres": list(dict.fromkeys([*_titres(ev, par_id), *ancien.get("titres", [])]))[:TITRES_MAX],
        }
    limite = (jour - timedelta(days=JOURS)).isoformat()
    m["faits"] = sorted((f for f in par_cle.values() if f["vu_le"] >= limite), key=lambda f: f["vu_le"], reverse=True)
    sauver(m)


def refuser(ev: dict, par_id: dict, par: str, motif: str, le: str) -> None:
    """Un humain a écarté ce fait : l'agent l'oublie et ne le comptera plus."""
    m = charger()
    titres = _titres(ev, par_id)
    m["faits"] = [f for f in m["faits"] if f["cle"] != ev.get("en_memoire") and not set(f["titres"]) & set(titres)]
    if not any(set(r["titres"]) & set(titres) for r in m["refuses"]):
        m["refuses"].append({"titre": ev["titre"], "titres": titres, "categorie": ev["categorie"], "par": par, "motif": motif, "le": le})
    sauver(m)


def accepter(ev: dict, par_id: dict) -> None:
    """Annule un refus."""
    m = charger()
    titres = set(_titres(ev, par_id))
    m["refuses"] = [r for r in m["refuses"] if not set(r["titres"]) & titres]
    sauver(m)


if __name__ == "__main__":
    m = charger()
    for f in m["faits"]:
        print(f"{f['vu_le']}  {len(f['sources']):>2} médias  gravité {f['gravite']}  {f['effet']:<11} {f['titre'][:90]}")
    print(f"{len(m['faits'])} faits en mémoire, {len(m['refuses'])} écartés par un humain")
