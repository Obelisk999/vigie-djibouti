"""Le Classeur : de quoi parle ce titre ? Le second modèle entraîné par nous (régression logistique, 420 titres annotés).

Les règles de referentiel.py passent d'abord. Le Classeur ne sert qu'à rattraper les titres utiles qu'elles ont ratés :
un mot inattendu, une tournure nouvelle, une langue moins bien couverte. L'entraînement est dans livrables/3_Modeles.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

import referentiel

FICHIER = Path(__file__).resolve().parent / "modeles" / "classeur.npz"
CERTITUDE = 0.60     # en dessous, on ne rattrape pas le titre


class Classeur:
    def __init__(self, chemin: Path = FICHIER):
        z = np.load(chemin)
        self.poids, self.biais, self.moyenne = z["poids"], z["biais"], z["moyenne"]
        self.classes = [str(c) for c in z["classes"]]

    def sujets(self, titres: list[str], empreintes: list) -> list[str | None]:
        """La catégorie de chaque titre, ou None s'il est hors sujet."""
        regles = [referentiel.categorie(t) for t in titres]
        avis = np.array([[0.5 * ((r or "hors_sujet") == k) for k in self.classes] for r in regles])
        notes = (np.hstack([np.array(empreintes), avis]) - self.moyenne) @ self.poids.T + self.biais
        p = np.exp(notes - notes.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        trouves = [(self.classes[k], x[k]) for x, k in zip(p, p.argmax(1))]
        return [r or (c if c != "hors_sujet" and sur >= CERTITUDE else None) for r, (c, sur) in zip(regles, trouves)]


def charger() -> Classeur | None:
    try:
        return Classeur()
    except (OSError, KeyError, ValueError):
        return None
