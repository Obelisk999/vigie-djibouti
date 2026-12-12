"""Score de risque : poids de chaque fait, cumul par catégorie, score global, niveau et solidité du niveau.

Trois règles, corrigées après avoir mesuré les défauts de la première version :
  1. ajouter une menace ne fait jamais baisser le score (l'ancienne moyenne le permettait) ;
  2. exiger plus de médias change l'étiquette « confirmé », jamais le niveau : être plus prudent ne rend pas la mer plus calme ;
  3. un fait a l'âge de son dernier article : élargir la période ne vieillit plus une crise qui dure encore.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import config

PLEINE_CONFIANCE = 5   # nombre de médias à partir duquel un fait pèse de tout son poids


def _age_jours(ev: dict, aujourd_hui: date) -> float:
    try:
        d = date.fromisoformat((ev.get("vu_le") or ev["date"])[:10])
    except (KeyError, ValueError):
        return 0.0
    return max(0.0, (aujourd_hui - d).days)


def confiance(nb_sources: int, contredit: bool = False) -> float:
    """0 pour un seul média, puis 25 % par média de plus, 100 % à partir de cinq."""
    c = min(1.0, max(0.0, (nb_sources - 1) / (PLEINE_CONFIANCE - 1)))
    return c / 2 if contredit else c


def poids_evenement(ev: dict, aujourd_hui: date, nb_sources: int | None = None) -> float:
    """s = (gravité / 5) x confiance x proximité x 0,5^(âge / demi-vie)."""
    if ev["effet"] != "risque":
        return 0.0
    n = ev.get("nb_sources", 0) if nb_sources is None else nb_sources
    return (
        ev["gravite"] / 5
        * confiance(n, bool(ev.get("contradiction", "").strip()))
        * config.POIDS_PROXIMITE[ev["proximite"]]
        * 0.5 ** (_age_jours(ev, aujourd_hui) / config.DEMI_VIE_JOURS)
    )


def niveau(score: float) -> str:
    if score >= config.SEUIL_ROUGE:
        return "rouge"
    if score >= config.SEUIL_ORANGE:
        return "orange"
    return "vert"


def _par_categorie(poids: list[tuple[str, float]], trafic: dict | None) -> dict[str, float]:
    notes = {}
    for cle in config.CATEGORIES:
        reste = 1.0
        for categorie, p in poids:
            if categorie == cle:
                reste *= 1 - p
        for x in (trafic or {}).get("lieux", []):
            if x["categorie"] == cle:
                reste *= 1 - x["poids"]
        notes[cle] = 1 - reste
    return notes


def _global(notes: dict[str, float]) -> float:
    """Chaque catégorie ajoute du risque selon son importance ; aucune ne peut en retirer."""
    maxi = max(p for _, p in config.CATEGORIES.values())
    reste = 1.0
    for cle, s in notes.items():
        reste *= 1 - s * config.CATEGORIES[cle][1] / maxi
    return 100 * (1 - reste)


def _score(evenements: list[dict], jour: date, trafic: dict | None, decale: int = 0, sans: dict | None = None) -> float:
    poids = [(ev["categorie"], poids_evenement(ev, jour, max(0, ev.get("nb_sources", 0) + decale)))
             for ev in evenements if ev is not sans]
    return _global(_par_categorie(poids, trafic))


def fourchette(evenements: list[dict], jour: date, trafic: dict | None) -> dict:
    """Le niveau tient-il si l'on s'est un peu trompé ? On refait le calcul sans le fait le plus lourd, puis avec un média de plus
    ou de moins par fait. Un fait rapporté par un seul média reste une rumeur : il ne remonte pas."""
    base = _score(evenements, jour, trafic)
    corrobores = [ev for ev in evenements if ev.get("nb_sources", 0) >= 2]
    essais = [base, _score(corrobores, jour, trafic, -1), _score(corrobores, jour, trafic, +1)]
    essais += [_score(evenements, jour, trafic, sans=ev) for ev in evenements if ev.get("poids")]
    bas, haut = round(min(essais), 1), round(max(essais), 1)
    return {"bas": bas, "haut": haut, "solide": niveau(bas) == niveau(haut), "niveau_bas": niveau(bas), "niveau_haut": niveau(haut)}


def calculer(evenements: list[dict], trafic: dict | None = None, jour: date | None = None) -> dict:
    """Le score de la presse. Une chute de trafic mesurée par PortWatch peut l'aggraver, jamais l'alléger."""
    jour = jour or datetime.now(timezone.utc).date()
    for ev in evenements:
        ev["poids"] = round(poids_evenement(ev, jour), 3)
    notes = _par_categorie([(ev["categorie"], poids_evenement(ev, jour)) for ev in evenements], trafic)
    total = round(_global(notes), 1)
    categories = {cle: {"libelle": libelle, "poids": poids, "score": round(100 * notes[cle], 1), "niveau": niveau(100 * notes[cle])}
                  for cle, (libelle, poids) in config.CATEGORIES.items()}
    return {"global": total, "niveau": niveau(total), "categories": categories, "fourchette": fourchette(evenements, jour, trafic), "formule": 2}
