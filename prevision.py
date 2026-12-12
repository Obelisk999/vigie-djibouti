"""Prévoir le nombre de navires dans une, deux et trois semaines, et ce que l'actualité y change.

La référence : la moyenne des quatre dernières semaines, avec l'intervalle où 8 prévisions sur 10 sont tombées
l'année passée. En temps normal, rien ne fait mieux (livrables/3_Modeles).

Avec l'actualité : quand l'alerte est orange ou rouge, la moyenne se trompe toujours dans le même sens. L'agent
la corrige alors de l'erreur moyenne de ses quatre dernières prévisions faites en alerte, au même horizon et au même
lieu, dont il connaît déjà le résultat. En vert, il ne corrige rien. L'actualité dit donc *quand* ne plus croire la
moyenne ; les navires disent *de combien*.

Les semaines sont numérotées de 0 à n-1. Une prévision « faite en o » connaît les semaines 0 à o-1 et le niveau
d'alerte de la semaine o-1 ; à l'horizon h, elle vise la semaine o-1+h.
"""

from __future__ import annotations

HORIZONS = (1, 2, 3)
BASE = 4             # semaines moyennées
ANNEE = 52           # semaines d'erreurs passées pour l'intervalle
MEMOIRE = 4          # prévisions en alerte retenues pour la correction
OUBLI = 26           # une erreur de plus de six mois ne compte plus : la situation a changé
ALERTE = ("orange", "rouge")


def _moyenne(v: list[float]) -> float:
    return sum(v) / len(v)


def hebdo(valeurs: list[float]) -> list[float]:
    """Moyennes par semaine ; la dernière semaine finit au dernier jour connu."""
    r = len(valeurs) % 7
    return [_moyenne(valeurs[i:i + 7]) for i in range(r, len(valeurs) - 6, 7)]


def base(sem: list[float], o: int) -> float:
    return _moyenne(sem[o - BASE:o])


def reference(sem: list[float], h: int, o: int | None = None) -> dict:
    """La moyenne des 4 semaines, et l'intervalle tiré des erreurs de l'année passée à cet horizon (connues en o)."""
    o = len(sem) if o is None else o
    ecarts = sorted(sem[j] - base(sem, j + 1 - h) for j in range(max(BASE - 1 + h, o - ANNEE), o))
    valeur = base(sem, o)
    if len(ecarts) < 10:
        return {"valeur": valeur, "bas": None, "haut": None}
    k = len(ecarts) // 10
    return {"valeur": valeur, "bas": max(0.0, valeur + ecarts[k]), "haut": valeur + ecarts[-k - 1]}


def correction(sem: list[float], niveaux: dict[int, str], h: int, o: int) -> tuple[float, int]:
    """Erreur relative moyenne des dernières prévisions faites en alerte, à l'horizon h, dont le résultat est connu en o.

    `niveaux` donne le niveau d'alerte de chaque semaine rejouée. Renvoie la correction et le nombre de prévisions
    qui la fondent (0 : aucune encore, la correction vaut 0)."""
    passees = [(j + 1 - h, sem[j] / base(sem, j + 1 - h) - 1) for j in range(max(BASE - 1 + h, o - OUBLI), o)
               if niveaux.get(j - h) in ALERTE and base(sem, j + 1 - h) > 0]
    dernieres = [r for _, r in passees[-MEMOIRE:]]
    return (_moyenne(dernieres), len(dernieres)) if dernieres else (0.0, 0)


def avec_actualite(sem: list[float], niveaux: dict[int, str], h: int, o: int | None = None) -> dict:
    """La référence, corrigée si le niveau connu en o (celui de la semaine o-1) est une alerte."""
    o = len(sem) if o is None else o
    ref = reference(sem, h, o)
    c, nb = correction(sem, niveaux, h, o) if niveaux.get(o - 1) in ALERTE else (0.0, 0)
    f = 1 + c
    return {"valeur": ref["valeur"] * f, "bas": None if ref["bas"] is None else ref["bas"] * f,
            "haut": None if ref["haut"] is None else ref["haut"] * f, "correction": c, "fondee_sur": nb}


def niveaux_rejoues() -> list[tuple[str, str, str]]:
    """(lundi, dimanche, niveau) de chaque semaine rejouée : 2022, 2023 et 2026 (voir rejeu.py)."""
    import json
    from pathlib import Path
    racine = Path(__file__).resolve().parent / "rejeu"
    semaines = []
    for fichier in (racine / "temoin_2022" / "resultats.json", racine / "resultats.json", racine / "crise_2026" / "resultats.json"):
        if fichier.exists():
            semaines += [(x["debut"], x["fin"], x["niveau"]) for x in json.loads(fichier.read_text(encoding="utf-8"))["semaines"]]
    return sorted(semaines)


def previsions(semaines: list, niveau: str | None) -> list[dict]:
    """La prévision du site pour un lieu. `semaines` : [[dernier jour, navires par jour], ...] (portwatch.analyser) ;
    `niveau` : le niveau d'alerte de la dernière analyse."""
    from datetime import date, timedelta
    fins = [date.fromisoformat(j) for j, _ in semaines]
    sem = [v for _, v in semaines]
    niveaux = {}
    for debut, fin, n in niveaux_rejoues():
        k = next((i for i, f in enumerate(fins) if date.fromisoformat(debut) <= f <= date.fromisoformat(fin)), None)
        if k is not None:
            niveaux[k] = n
    if niveau:
        niveaux[len(sem) - 1] = niveau
    sortie = []
    for h in HORIZONS:
        ref, act = reference(sem, h), avec_actualite(sem, niveaux, h)
        sortie.append({"horizon": h, "du": fins[-1] + timedelta(7 * h - 6), "au": fins[-1] + timedelta(7 * h), "reference": ref, "actualite": act,
                       "corrige": niveau in ALERTE and act["fondee_sur"] > 0})
    return sortie


def tendance(sem: list[float], h: int, o: int) -> float:
    """Témoin sans actualité : la moyenne corrigée de ses 4 dernières erreurs, quel que soit le niveau."""
    erreurs = [sem[j] / base(sem, j + 1 - h) - 1 for j in range(max(BASE - 1 + h, o - MEMOIRE), o) if base(sem, j + 1 - h) > 0]
    return base(sem, o) * (1 + (_moyenne(erreurs) if erreurs else 0.0))
