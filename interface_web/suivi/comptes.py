"""Les comptes et les rôles : qui peut lancer, trier les faits, signer.

Le circuit de validation suit le rapport (tableau 14) :
  - Lecteur              : voit tout (exploitation, direction commerciale) ;
  - Officier de permanence (capitainerie) : lance et arrête les analyses, accepte ou écarte les faits, signe un niveau vert ;
  - Validateur           : commandant de port ou agent de sûreté ; signe un niveau orange. Un niveau rouge demande deux validateurs
                           différents (le commandant et l'agent de sûreté) ;
  - Administrateur       : tous les droits (les deux étudiants).
Le niveau qui décide de la signature est le plus haut entre celui de l'agent et celui recalculé après le tri :
écarter des faits pour faire passer un rouge au vert ne dispense pas de la signature du commandant.

Les comptes ne sont pas dans une base de données : le disque gratuit de Render s'efface à chaque mise en veille.
Ils sont lus dans la variable VIGIE_COMPTES (en ligne) ou dans agent_djibouti/comptes.txt (sur le PC), une ligne par compte :
    identifiant|rôle|Nom affiché|Fonction|empreinte du mot de passe
Les mots de passe n'y sont jamais en clair : on les crée avec gerer_comptes.bat (comptes.py).

Sur le PC du projet sans aucun compte, le site reste « poste unique » : tout est permis, comme avant.
Connexion : un cookie signé pour les pages, un jeton signé (en-tête Authorization) pour l'application.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from functools import wraps
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.http import JsonResponse
from django.shortcuts import redirect, render

ROLES = {
    "lecteur": "Lecteur",
    "officier": "Officier de permanence",
    "validateur": "Validateur",
    "admin": "Administrateur",
}
RANG = {"lecteur": 0, "officier": 1, "validateur": 2, "admin": 3}
ORDRE_NIVEAUX = {"vert": 0, "orange": 1, "rouge": 2}

COOKIE = "vigie_compte"
DUREE_S = 30 * 24 * 3600          # une connexion dure 30 jours
SEL_JETON = "vigie-djibouti/api"


@dataclass(frozen=True)
class Compte:
    identifiant: str
    role: str
    nom: str
    fonction: str
    empreinte: str = ""

    @property
    def role_label(self) -> str:
        return ROLES.get(self.role, self.role)

    @property
    def version(self) -> str:
        """Change avec le mot de passe : changer le mot de passe déconnecte partout."""
        return hashlib.sha256(self.empreinte.encode()).hexdigest()[:12]

    def public(self) -> dict:
        return {"identifiant": self.identifiant, "role": self.role, "role_label": self.role_label, "nom": self.nom, "fonction": self.fonction}


# Sur le PC sans compte : un seul poste, qui a tous les droits (et signe avec le nom tapé dans le formulaire)
POSTE_LOCAL = Compte("poste", "admin", "", "")


def lire(texte: str) -> dict[str, Compte]:
    comptes = {}
    for ligne in texte.replace(";", "\n").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        parts = [p.strip() for p in ligne.split("|")]
        if len(parts) != 5 or parts[1] not in ROLES or not parts[4]:
            continue
        comptes[parts[0].lower()] = Compte(parts[0].lower(), parts[1], parts[2], parts[3], parts[4])
    return comptes


def ligne(identifiant: str, role: str, nom: str, fonction: str, mot_de_passe: str) -> str:
    nettoie = lambda s: " ".join(s.replace("|", " ").replace(";", " ").split())
    return "|".join([nettoie(identifiant).lower(), role, nettoie(nom), nettoie(fonction), make_password(mot_de_passe)])


def comptes() -> dict[str, Compte]:
    return lire(settings.COMPTES_TEXTE)


def actifs() -> bool:
    """Les comptes s'appliquent en ligne, ou sur le PC dès qu'un compte existe."""
    return settings.EN_LIGNE or bool(comptes())


# --- Se connecter -----------------------------------------------------------------------------

def verifier(identifiant: str, mot_de_passe: str) -> Compte | None:
    c = comptes().get((identifiant or "").strip().lower())
    if c and check_password(mot_de_passe or "", c.empreinte):
        return c
    if not c:
        make_password(mot_de_passe or "")   # même coût que pour un vrai compte : on ne devine pas les identifiants au chronomètre
    time.sleep(1.5)       # freine les essais au hasard
    return None


def jeton(c: Compte) -> str:
    return signing.dumps({"u": c.identifiant, "v": c.version}, salt=SEL_JETON, compress=True)


def _depuis(valeur: dict | None) -> Compte | None:
    if not valeur:
        return None
    c = comptes().get(valeur.get("u", ""))
    return c if c and c.version == valeur.get("v") else None


def identifier(request) -> Compte | None:
    """Le compte de la requête. Pages : le cookie. API : le jeton seulement (pas le cookie, pour qu'un autre site
    ne puisse pas agir au nom d'un visiteur connecté)."""
    if not actifs():
        return POSTE_LOCAL
    if request.path.startswith("/api/"):
        entete = request.headers.get("Authorization", "")
        if not entete.startswith("Bearer "):
            return None
        try:
            return _depuis(signing.loads(entete[7:], salt=SEL_JETON, max_age=DUREE_S))
        except signing.BadSignature:
            return None
    try:
        valeur = request.get_signed_cookie(COOKIE, salt=SEL_JETON, max_age=DUREE_S)
    except (KeyError, signing.BadSignature):
        return None
    u, _, v = valeur.partition(":")
    return _depuis({"u": u, "v": v})


def poser_cookie(reponse, c: Compte) -> None:
    reponse.set_signed_cookie(COOKIE, f"{c.identifiant}:{c.version}", salt=SEL_JETON, max_age=DUREE_S,
                              secure=settings.EN_LIGNE, httponly=True, samesite="Lax")


# --- Les droits -------------------------------------------------------------------------------

def _rang(c: Compte | None) -> int:
    return RANG.get(c.role, -1) if c else -1


def droits(c: Compte | None) -> dict:
    r = _rang(c)
    return {"lire": r >= 0 or settings.LECTURE_PUBLIQUE, "lancer": r >= 1, "arreter": r >= 1, "decider": r >= 1,
            "signer_vert": r >= 1, "signer_orange": r >= 2, "signer_rouge": r >= 2, "rouvrir": r >= 2}


def niveau_exige(niveau_agent: str | None, niveau_recalcule: str | None) -> str:
    """Le plus haut des deux : c'est lui qui dit qui doit signer."""
    return max((niveau_agent or "vert", niveau_recalcule or "vert"), key=lambda n: ORDRE_NIVEAUX.get(n, 0))


def peut_signer(c: Compte | None, niveau: str, validation: dict) -> tuple[bool, str]:
    """(oui ou non, la raison à afficher)."""
    d = droits(c)
    if validation.get("signature"):
        return False, "Analyse déjà validée."
    if not d["signer_vert"]:
        return False, "Connectez-vous avec un compte d'officier ou de validateur pour valider."
    if niveau == "vert":
        return True, ""
    if not d[f"signer_{niveau}"]:
        qui = "au commandant de port ou à l'agent de sûreté" if niveau == "orange" else "au commandant de port et à l'agent de sûreté"
        return False, f"Niveau {niveau} : la signature revient {qui} (compte validateur)."
    visa = validation.get("visa")
    if niveau == "rouge" and visa and visa.get("identifiant") == c.identifiant and c is not POSTE_LOCAL:
        return False, "Niveau rouge : un second validateur, différent du premier, doit contresigner."
    return True, ""


# --- Protéger les vues ------------------------------------------------------------------------

def _refus(request, message: str, statut: int):
    if request.path.startswith("/api/"):
        r = JsonResponse({"erreur": message}, status=statut, json_dumps_params={"ensure_ascii": False})
        r["Access-Control-Allow-Origin"] = "*"
        return r
    if request.compte is None:
        return redirect(f"/connexion/?suivant={quote(request.get_full_path())}")
    return render(request, "suivi/refus.html", {"message": message}, status=statut)


def exige(droit: str):
    """@exige("lancer") : la vue n'est permise qu'aux comptes qui ont ce droit."""
    def decorateur(vue):
        @wraps(vue)
        def enveloppe(request, *args, **kwargs):
            if request.method == "OPTIONS" or droits(request.compte).get(droit):
                return vue(request, *args, **kwargs)
            if request.compte is None:
                return _refus(request, "Connectez-vous pour faire cela.", 401)
            return _refus(request, f"Votre rôle ({request.compte.role_label.lower()}) ne permet pas de faire cela.", 403)
        return enveloppe
    return decorateur


# Ouverts à tous : la connexion, et de quoi installer l'application (page, APK, numéro de version)
LIBRES = ("/connexion/", "/api/connexion/", "/static/", "/favicon", "/application/", "/app/", "/api/version/")


class Intendant:
    """Attache le compte à chaque requête ; en mode privé, renvoie les visiteurs vers la page de connexion."""

    def __init__(self, suivant):
        self.suivant = suivant

    def __call__(self, request):
        request.compte = identifier(request)
        if request.compte is None and not settings.LECTURE_PUBLIQUE and not request.path.startswith(LIBRES) and request.method != "OPTIONS":
            return _refus(request, "Site privé : connectez-vous.", 401)
        return self.suivant(request)
