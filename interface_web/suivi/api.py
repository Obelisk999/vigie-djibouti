"""L'API de l'application mobile (Flutter) : les mêmes données que les pages, en JSON.

Lecture libre, comme le site (sauf en mode privé, VIGIE_PRIVE=1). Les actions suivent les rôles de suivi/comptes.py :
l'application se connecte par /api/connexion/ et envoie ensuite son jeton dans l'en-tête Authorization: Bearer.
Les réponses portent un en-tête CORS ouvert : l'application web (Flutter web) peut lire l'API depuis une autre adresse.
"""

from __future__ import annotations

import json
from datetime import datetime

from django.conf import settings
from django.http import Http404, JsonResponse
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt

from . import comptes
from . import executions as ex
from . import moteur
from . import views as v

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def _json(donnees: dict, status: int = 200) -> JsonResponse:
    return _cors(JsonResponse(donnees, status=status, json_dumps_params={"ensure_ascii": False}))


def _cors(r):
    r["Access-Control-Allow-Origin"] = "*"
    r["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    r["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return r


def _ouvert(vue):
    """Répond aux requêtes de contrôle CORS (OPTIONS) et transforme une page introuvable en erreur JSON."""
    def enveloppe(request, *args, **kwargs):
        if request.method == "OPTIONS":
            return _json({})
        try:
            return vue(request, *args, **kwargs)
        except (Http404, FileNotFoundError):
            return _json({"erreur": "Introuvable."}, status=404)
    enveloppe.__name__ = vue.__name__
    return csrf_exempt(enveloppe)


def _absolu(request, chemin: str) -> str:
    return request.build_absolute_uri(chemin)


def _evenement(ev: dict) -> dict:
    """Un fait, réduit à ce que montre l'application."""
    return {
        "numero": ev["numero"], "titre": ev.get("titre", ""), "resume": ev.get("resume", ""), "date": ev.get("date", ""),
        "categorie": ev.get("categorie_label", ""), "proximite": ev.get("proximite_label", ""), "effet": ev.get("effet", ""),
        "effet_label": ev.get("effet_label", ""), "gravite": ev.get("gravite"), "poids": ev.get("poids") or 0,
        "statut": ev.get("statut", ""), "statut_label": (ev.get("statut_aff") or {}).get("label", ""),
        "nb_sources": ev.get("nb_sources", 0), "contradiction": ev.get("contradiction", ""), "langues": ev.get("langues_label", ""),
        "souvenir": bool(ev.get("souvenir")),
        "articles": [{"titre": a["titre"], "url": a["url"], "media": a.get("media") or a["domaine"], "date": a["date"][:10], "notes": a.get("notes", [])}
                     for a in ev.get("liste_articles", [])[:12]],
    }


def _trafic(releve: dict | None) -> dict | None:
    if not releve or not releve.get("lieux"):
        return None
    garde = ("cle", "nom", "unite", "sens", "variation", "variation_txt", "recent", "recent_txt", "avant", "avant_txt", "constat", "fin_txt")
    return {"titre": releve.get("titre", ""), "phrase": releve.get("phrase", ""), "source": releve.get("source", ""),
            "lieux": [{**{k: x.get(k) for k in garde}, "prevision": x.get("prevision"), "semaines": x["semaines"][-26:]} for x in releve["lieux"]]}


def _previsions(p: dict | None) -> dict | None:
    if not p:
        return None
    return {"phrase": p["phrase"], "corrige": p["corrige"],
            "lieux": [{"nom": l["nom"], "cle": l["cle"], "unite": l["unite"], "horizons": l["horizons"]} for l in p["lieux"]]}


def _niveau(code: str | None) -> dict | None:
    n = v._niveau(code)
    return {"code": n["code"], "label": n["label"]} if n else None


def _resume(e: dict) -> dict:
    return {"id": e["id"], "date": e["date"], "etat": e["etat"], "etat_label": v.ETATS.get(e["etat"], v.ETATS["erreur"])["label"],
            "score": e["score"], "niveau": _niveau(e["niveau"]), "incomplet": e["incomplet"], "fournisseur": e.get("fournisseur", ""),
            "nb_articles": e.get("nb_articles", 0), "nb_evenements": e.get("nb_evenements", 0), "collecte_seule": e.get("collecte_seule", False),
            "message": e.get("message", "")}


def _formulaire(request) -> dict:
    f = v._formulaire(request)
    return {"analyses_ouvertes": f["analyses"], "choix": f["choix"], "modeles": f["modeles"], "defauts": f["defauts"], "en_cours": f["en_cours"]}


def _moi(request) -> dict:
    c = request.compte
    return {"compte": c.public() if c and c is not comptes.POSTE_LOCAL else None, "droits": comptes.droits(c),
            "comptes_actifs": comptes.actifs(), "lecture_publique": settings.LECTURE_PUBLIQUE}


def _corps(request) -> dict:
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return {}


@_ouvert
def accueil(request):
    executions = ex.lister()
    notees = [e for e in executions if e["score"] is not None and e["etat"] != "en_cours"]
    derniere = next((e for e in notees if not e["incomplet"]), notees[0] if notees else None)
    sortie = {"meteo": v._meteo(None), "derniere": None, "barres": [], "evenements": [], "trafic": None, "previsions": None, "equipage": [],
              "synthese": None, "fourchette": None, "signature": None}
    if derniere:
        scores = ex.scores(derniere["id"])
        donnees = ex.detail(derniere["id"])
        evenements, _ = v._evenements(donnees, {a["id"]: a for a in donnees["articles"]})
        previsions = v._previsions(donnees["trafic"], None if derniere["incomplet"] else derniere["niveau"])
        meteo = v._meteo(None if derniere["incomplet"] else derniere["niveau"])
        if derniere["incomplet"]:
            meteo["phrase"] = "La dernière analyse a été coupée avant la fin : son score ne reflète qu'une partie des articles."
        sortie |= {
            "meteo": meteo, "derniere": _resume(derniere), "score": (scores or {}).get("global"),
            "barres": [{"libelle": b["libelle"], "score": b["score"], "poids": b["poids"], "niveau": (b["niveau"] or {}).get("code")} for b in v._barres(scores)],
            "evenements": [_evenement(e) for e in evenements[:12]],
            "trafic": _trafic(donnees["trafic"]), "previsions": _previsions(previsions),
            "equipage": [{"role": a["role"], "nom": a["nom"], "tache": a["tache"], "phrase": a["phrase"], "bilan": b}
                         for a, b in zip(v.EQUIPAGE, v._bilan_equipage(derniere))],
            "synthese": donnees["synthese"], "fourchette": (scores or {}).get("fourchette"),
            "signature": ex.lire_validation(derniere["id"]).get("signature"),
        }
    sortie |= {"historique": [{**h, "niveau": h["niveau"]} for h in ex.historique()], "min_sources": ex.AGENT.MIN_SOURCES,
               "direct": next((e["id"] for e in executions if e["etat"] == "en_cours"), None), "formulaire": _formulaire(request),
               "en_ligne": settings.EN_LIGNE, "moi": _moi(request)}
    return _json(sortie)


@_ouvert
def capteurs(request):
    c = json.loads(json.dumps(moteur.capteurs()))      # copie : le relevé gardé en cache n'est pas modifié
    if c.get("meteo"):
        for j in c["meteo"]["prevision"]:
            j["jour"] = JOURS[datetime.fromisoformat(j["date"]).weekday()]
    if c.get("satellite"):
        c["satellite"]["url"] = _absolu(request, reverse("satellite"))
    return _json(c)


@_ouvert
def navires(request):
    return _json(ex.navires_au_port())


@_ouvert
def analyses(request):
    return _json({"analyses": [_resume(e) for e in ex.lister()], "formulaire": _formulaire(request), "moi": _moi(request)})


@_ouvert
def analyse(request, ident: str):
    if not ex.dossier(ident).exists():
        raise Http404
    donnees = ex.detail(ident)
    prog = ex.progression(ident)
    min_sources = prog.get("options", {}).get("min_sources", ex.AGENT.MIN_SOURCES)
    evenements, _ = v._evenements(donnees, {a["id"]: a for a in donnees["articles"]}, min_sources)
    avertissements = prog.get("avertissements") or donnees["meta"].get("avertissements") or []
    scores = donnees["scores"]
    incomplet = bool(scores) and (prog["etat"] in ("erreur", "interrompu") or bool(avertissements))
    niveau = scores["niveau"] if scores else None
    return _json({
        "id": ident, "date": ex.date_affichee(ident), "etat": prog["etat"], "etat_label": v.ETATS.get(prog["etat"], v.ETATS["erreur"])["label"],
        "message": prog.get("message", ""), "incomplet": incomplet, "avertissements": avertissements,
        "meteo": v._meteo(None if incomplet else niveau), "niveau": _niveau(niveau), "score": (scores or {}).get("global"),
        "fourchette": (scores or {}).get("fourchette"),
        "barres": [{"libelle": b["libelle"], "score": b["score"], "poids": b["poids"], "niveau": (b["niveau"] or {}).get("code")} for b in v._barres(scores)],
        "synthese": donnees["synthese"], "evenements": [_evenement(e) for e in evenements],
        "nb_articles": len(donnees["articles"]), "nb_medias": ex.nb_medias(ident), "min_sources": min_sources,
        "etapes": [{"nom": e["nom"], "tache": e["tache"], "etat": e["etat"]} for e in v._etapes(prog)],
        "rapport": _absolu(request, reverse("rapport_html", args=[ident])) if (ex.dossier(ident) / "rapport.html").exists() else None,
        "validation": _validation(request, ident, scores, donnees["validation"]) if scores else None,
        "arretable": ex.arretable(ident), "moi": _moi(request),
        "page": _absolu(request, reverse("execution", args=[ident])),
    })


def _validation(request, ident: str, scores: dict | None, val: dict) -> dict:
    """La salle de validation : décisions, visa, signature, et ce que ce compte peut y faire."""
    s = v._signature(request, ident, scores, val)
    sc = val.get("scores") or scores or {}
    return {"decisions": val.get("decisions", {}), "signature": val.get("signature"), "visa": val.get("visa"),
            "score": sc.get("global"), "niveau": _niveau(sc.get("niveau")), "niveau_exige": s["niveau"],
            "peut_signer": s["permise"], "raison": s["raison"], "controle": [{"cle": k, "texte": t} for k, t in moteur.CONTROLE],
            "peut_decider": comptes.droits(request.compte)["decider"] and not val.get("signature") and not val.get("visa"),
            "peut_rouvrir": comptes.droits(request.compte)["rouvrir"] and bool(val.get("signature") or val.get("visa"))}


@_ouvert
def statut(request, ident: str):
    if not ex.dossier(ident).exists():
        raise Http404
    return _cors(v.statut(request, ident))


@_ouvert
def question(request):
    return _cors(v.question(request))


@_ouvert
def epreuve(request):
    p = moteur.preuves()
    semaines = [{k: s[k] for k in ("debut", "score", "niveau", "navires", "articles", "confirmes")} for s in (p["rejeu"] or {"semaines": []})["semaines"]]
    return _json({"lieu": (p["rejeu"] or {}).get("lieu", ""), "semaines": semaines, "mesures": p["mesures"] or []})


@_ouvert
@comptes.exige("lancer")
def lancer(request):
    """Lance une analyse. Corps JSON : {fournisseur, jours, min_sources, collecte_seule}."""
    if request.method != "POST":
        return _json({"erreur": "Utilisez POST."}, status=405)
    corps = _corps(request)
    fournisseur = corps.get("fournisseur") if corps.get("fournisseur") in v._choix() else v._choix()[0]

    def entier(nom: str, defaut: int, mini: int, maxi: int) -> int:
        try:
            return min(maxi, max(mini, int(corps.get(nom, defaut))))
        except (TypeError, ValueError):
            return defaut

    try:
        ident = ex.lancer(jours=entier("jours", ex.AGENT.JOURS, 1, 30), min_sources=entier("min_sources", ex.AGENT.MIN_SOURCES, 1, 10),
                          sans_gdelt=False, sans_relance=False, collecte_seule=bool(corps.get("collecte_seule")), fournisseur=fournisseur)
    except RuntimeError as exc:
        return _json({"erreur": str(exc)}, status=409)
    return _json({"id": ident, "fournisseur": fournisseur})


# --- Comptes et validation ---------------------------------------------------------------------

@_ouvert
def connexion(request):
    """{identifiant, mot_de_passe} -> {jeton, compte, droits}. Le jeton dure 30 jours."""
    if request.method != "POST":
        return _json({"erreur": "Utilisez POST."}, status=405)
    corps = _corps(request)
    c = comptes.verifier(str(corps.get("identifiant", "")), str(corps.get("mot_de_passe", "")))
    if not c:
        return _json({"erreur": "Identifiant ou mot de passe incorrect."}, status=401)
    return _json({"jeton": comptes.jeton(c), "compte": c.public(), "droits": comptes.droits(c)})


@_ouvert
def moi(request):
    return _json(_moi(request))


def _poste(request, ident: str) -> dict | None:
    if request.method != "POST":
        return None
    if not ex.dossier(ident).exists():
        raise Http404
    return _corps(request)


@_ouvert
@comptes.exige("decider")
def decider(request, ident: str):
    corps = _poste(request, ident)
    if corps is None:
        return _json({"erreur": "Utilisez POST."}, status=405)
    try:
        moteur.decider(ident, int(corps.get("numero", 0)), str(corps.get("decision", "")))
    except (ValueError, TypeError) as exc:
        return _json({"erreur": str(exc)}, status=400)
    return _json(_validation(request, ident, ex.scores(ident), ex.lire_validation(ident)))


@_ouvert
@comptes.exige("signer_vert")
def signer(request, ident: str):
    """{coches: [...les six clés...], remarque}. Signe sous le nom du compte connecté."""
    corps = _poste(request, ident)
    if corps is None:
        return _json({"erreur": "Utilisez POST."}, status=405)
    val = ex.lire_validation(ident)
    s = v._signature(request, ident, ex.scores(ident), val)
    if not s["permise"]:
        return _json({"erreur": s["raison"]}, status=403)
    coches = [k for k, _ in moteur.CONTROLE if k in (corps.get("coches") or [])]
    if len(coches) != len(moteur.CONTROLE):
        return _json({"erreur": "Cochez les six points de contrôle avant de signer."}, status=400)
    c = request.compte
    nom = c.nom if c is not comptes.POSTE_LOCAL else (str(corps.get("nom", "")).strip() or "Poste du projet")
    moteur.signer(ident, nom, c.fonction or c.role_label if c is not comptes.POSTE_LOCAL else str(corps.get("fonction", "")).strip(),
                  coches, str(corps.get("remarque", "")).strip(), identifiant=c.identifiant, double=s["niveau"] == "rouge")
    return _json(_validation(request, ident, ex.scores(ident), ex.lire_validation(ident)))


@_ouvert
@comptes.exige("rouvrir")
def rouvrir(request, ident: str):
    if _poste(request, ident) is None:
        return _json({"erreur": "Utilisez POST."}, status=405)
    moteur.rouvrir(ident)
    return _json(_validation(request, ident, ex.scores(ident), ex.lire_validation(ident)))


@_ouvert
@comptes.exige("arreter")
def arreter(request, ident: str):
    if _poste(request, ident) is None:
        return _json({"erreur": "Utilisez POST."}, status=405)
    ex.arreter(ident)
    return _json({"ok": True})


@_ouvert
def version(request):
    """La dernière version de l'application, pour qu'elle propose la mise à jour. Ouvert à tous."""
    vp = v.version_publiee()
    if not vp:
        return _json({"erreur": "Pas encore d'application publiée."}, status=404)
    return _json({**vp, "apk": _absolu(request, reverse("apk"))})
