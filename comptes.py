"""Gérer les comptes du site et de l'application : qui peut lancer une analyse, trier les faits, signer.

    python comptes.py              menu
    python comptes.py ajouter      créer ou changer un compte (le mot de passe est demandé, jamais affiché)
    python comptes.py lister
    python comptes.py supprimer IDENTIFIANT
    python comptes.py render       la valeur à coller dans la variable VIGIE_COMPTES de Render

Les comptes du PC sont dans comptes.txt (jamais envoyé sur GitHub ni dans le zip). Les mots de passe n'y sont pas :
seulement leur empreinte (PBKDF2, comme Django). Les rôles et leurs droits : interface_web/suivi/comptes.py.
"""

from __future__ import annotations

import getpass
import re
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
FICHIER = ICI / "comptes.txt"
sys.path.insert(0, str(ICI / "interface_web"))

from django.conf import settings  # noqa: E402

settings.configure(EN_LIGNE=False, COMPTES_TEXTE="", LECTURE_PUBLIQUE=True)
from suivi.comptes import ROLES, lire, ligne  # noqa: E402

FONCTIONS = {"lecteur": "Exploitation", "officier": "Capitainerie", "validateur": "Commandant de port", "admin": "Équipe du projet"}
ROLE_AIDE = {
    "lecteur": "voit tout, ne change rien",
    "officier": "lance les analyses, trie les faits, signe un niveau vert",
    "validateur": "signe un niveau orange ; un rouge demande deux validateurs (commandant et sûreté)",
    "admin": "tous les droits",
}


def _lignes() -> list[str]:
    return [l for l in FICHIER.read_text(encoding="utf-8").splitlines() if l.strip()] if FICHIER.exists() else []


def _ecrire(lignes: list[str]) -> None:
    FICHIER.write_text("# Comptes de Vigie Djibouti (python comptes.py). Ne pas envoyer : empreintes des mots de passe.\n"
                       + "\n".join(l for l in lignes if not l.startswith("#")) + "\n", encoding="utf-8")


def lister() -> None:
    c = lire("\n".join(_lignes()))
    if not c:
        print("Aucun compte. Sans compte, le site du PC reste ouvert à tous (poste unique).")
    for x in c.values():
        print(f"  {x.identifiant:<16} {ROLES[x.role]:<24} {x.nom}, {x.fonction}")


def ajouter() -> None:
    ident = input("Identifiant (lettres, chiffres, . _ -) : ").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{2,40}", ident):
        sys.exit("Identifiant refusé.")
    print("Rôle :")
    cles = list(ROLES)
    for i, r in enumerate(cles, 1):
        print(f"  {i}. {ROLES[r]} : {ROLE_AIDE[r]}")
    try:
        role = cles[int(input("Numéro du rôle : ")) - 1]
    except (ValueError, IndexError):
        sys.exit("Rôle inconnu.")
    nom = input("Nom affiché (signe les validations) : ").strip() or ident
    fonction = input(f"Fonction [{FONCTIONS[role]}] : ").strip() or FONCTIONS[role]
    mdp = getpass.getpass("Mot de passe (10 caractères au moins, rien ne s'affiche) : ")
    if len(mdp) < 10:
        sys.exit("Mot de passe trop court.")
    if getpass.getpass("Encore une fois : ") != mdp:
        sys.exit("Les deux mots de passe diffèrent.")
    _ecrire([l for l in _lignes() if not l.lower().startswith(ident + "|")] + [ligne(ident, role, nom, fonction, mdp)])
    print(f"Compte {ident} enregistré dans comptes.txt.")
    print("Pour le site en ligne : python comptes.py render, puis coller la valeur dans VIGIE_COMPTES (Render, Environment).")


def supprimer(ident: str) -> None:
    avant = _lignes()
    apres = [l for l in avant if not l.lower().startswith(ident.lower() + "|")]
    _ecrire(apres)
    print("Compte supprimé." if len(apres) < len(avant) else "Compte introuvable.")


def render() -> None:
    lignes = [l for l in _lignes() if not l.startswith("#")]
    if not lignes:
        sys.exit("Aucun compte à envoyer.")
    print("Valeur de VIGIE_COMPTES (tout sur une ligne) :\n")
    print(";".join(lignes))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if not action:
        lister()
        action = {"1": "ajouter", "2": "supprimer", "3": "render"}.get(input("\n1. Ajouter ou changer  2. Supprimer  3. Valeur pour Render  (Entrée : quitter) : ").strip(), "")
    if action == "ajouter":
        ajouter()
    elif action == "lister":
        lister()
    elif action == "supprimer":
        supprimer(sys.argv[2] if len(sys.argv) > 2 else input("Identifiant : ").strip())
    elif action == "render":
        render()
