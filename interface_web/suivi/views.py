"""Pages de l'interface : accueil, exécution (suivi en direct), briefing plein écran, lancement."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.parse import urlencode

from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import carte, contexte
from . import comptes
from . import executions as ex
from . import moteur

NIVEAUX = {
    "vert": {"label": "Vert", "classe": "good", "icone": "✓"},
    "orange": {"label": "Orange", "classe": "serious", "icone": "!"},
    "rouge": {"label": "Rouge", "classe": "critical", "icone": "▲"},
}
# La météo du port : le niveau de risque devient un état de la mer (couleurs et houle dans base.css)
METEO = {
    "vert": ("Mer calme", "Aucun risque confirmé d'ampleur : le port et ses approches tournent normalement."),
    "orange": ("Mer agitée", "Des perturbations touchent le port, le détroit ou le corridor : à surveiller de près."),
    "rouge": ("Tempête", "Risque fort : une crise touche le port ou ses approches."),
    "brume": ("Brume", "Pas encore d'analyse complète. Lancez l'équipage pour y voir clair."),
}
STATUTS = {
    "confirme": {"label": "Confirmé", "classe": "good", "icone": "✓"},
    "partiel": {"label": "Partiel", "classe": "warning", "icone": "◐"},
    "contradictoire": {"label": "Contradictoire", "classe": "critical", "icone": "≠"},
    "non_confirme": {"label": "Non confirmé", "classe": "neutre", "icone": "○"},
}
ETATS = {
    "en_cours": {"label": "En cours", "classe": "info", "icone": "▶"},
    "termine": {"label": "Terminée", "classe": "good", "icone": "✓"},
    "erreur": {"label": "Erreur", "classe": "critical", "icone": "✕"},
    "interrompu": {"label": "Interrompue", "classe": "warning", "icone": "‖"},
}
PROXIMITE = {"port": "sur le port", "zone": "approches ou corridor", "regional": "effet régional"}
LANGUES = {"fr": "français", "en": "anglais", "ar": "arabe", "so": "somali"}
EFFET = {"risque": "Risque", "opportunite": "Opportunité", "neutre": "Neutre"}
ETAT_AGENT = {"fait": "fini", "actif": "travail", "echec": "panne", "a_venir": "repos"}

# Un agent par étape du pipeline, dans l'ordre (dessins : templates/suivi/_agent.html)
EQUIPAGE = [
    {"role": "guetteur", "nom": "Le Guetteur", "tache": "Collecte",
     "phrase": "Je lis la presse du monde entier, et je compte les navires avec PortWatch. Rien ne passe sans que je le voie."},
    {"role": "grutier", "nom": "Le Grutier", "tache": "Regroupement",
     "phrase": "Les articles qui racontent le même fait, je les charge dans le même conteneur."},
    {"role": "douanier", "nom": "Le Douanier", "tache": "Vérification",
     "phrase": f"Il me faut {ex.AGENT.MIN_SOURCES} médias indépendants pour tamponner un fait. Sinon, il reste à quai."},
    {"role": "meteo", "nom": "Le Météorologue", "tache": "Score de risque",
     "phrase": "Gravité, proximité, fraîcheur : je mesure la houle et j'annonce la couleur."},
    {"role": "capitaine", "nom": "Le Capitaine", "tache": "Synthèse",
     "phrase": "Je tiens le journal de bord et je donne mes recommandations."},
]


def _niveau(code: str | None) -> dict | None:
    return {**NIVEAUX[code], "code": code} if code in NIVEAUX else None


def _meteo(code: str | None) -> dict:
    cle = code if code in NIVEAUX else "brume"
    return {"mer": cle, "nom": METEO[cle][0], "phrase": METEO[cle][1]}


def _choix() -> list[str]:
    """Les modèles proposés : en ligne, Gemini, et les modèles locaux seulement si le tunnel vers le PC est réglé."""
    if not settings.EN_LIGNE:
        return ["local", "gemini", "claude"]
    return ["gemini", "local"] if settings.OLLAMA_DISTANT else ["gemini"]


def _formulaire(request) -> dict:
    """Ce dont a besoin la fenêtre de lancement, présente sur toutes les pages."""
    return {
        "cles": ex.cles_disponibles(),
        "analyses": comptes.droits(request.compte)["lancer"],
        "choix": _choix(),
        "defauts": {"jours": ex.AGENT.JOURS, "min_sources": ex.AGENT.MIN_SOURCES,
                    "fournisseur": "gemini" if settings.EN_LIGNE else ex.AGENT.FOURNISSEUR},
        "modeles": {"local": ex.AGENT.MODELE_LOCAL or ex.AGENT.profil_local()["modele"],
                    "gemini": ex.AGENT.MODELE_GEMINI, "claude": ex.AGENT.MODELE_CLAUDE},
        "en_cours": ex.execution_en_cours(),
    }


def _barres(scores: dict | None) -> list[dict]:
    """Scores par catégorie, triés ; largeurs en chaînes pour échapper à la localisation (virgule)."""
    if not scores:
        return []
    cats = sorted(scores["categories"].items(), key=lambda kv: kv[1]["score"], reverse=True)
    return [
        {"libelle": c["libelle"], "poids": c["poids"], "score": c["score"], "largeur": f"{c['score']:.1f}",
         "niveau": _niveau(c["niveau"])}
        for _, c in cats
    ]


def _graphique(hist: list[dict]) -> dict | None:
    """Coordonnées SVG de la courbe du score global (une valeur par exécution)."""
    if not hist:
        return None
    largeur, hauteur, gauche, droite, haut, bas = 640, 220, 44, 104, 14, 30
    n = len(hist)
    zone_x = largeur - gauche - droite
    zone_y = hauteur - haut - bas

    def x(i: int) -> float:
        return gauche + (i * zone_x / (n - 1) if n > 1 else zone_x / 2)

    def y(v: float) -> float:
        return haut + (100 - v) * zone_y / 100

    points = [
        {"x": f"{x(i):.1f}", "y": f"{y(p['score']):.1f}", "date": p["date"], "score": p["score"],
         "niveau": _niveau(p["niveau"])}
        for i, p in enumerate(hist)
    ]
    return {
        "largeur": largeur, "hauteur": hauteur,
        "x0": gauche, "x1": largeur - droite, "y_bas": f"{y(0):.1f}", "y_haut": f"{y(100):.1f}",
        "chemin": "M" + " L".join(f"{p['x']} {p['y']}" for p in points),
        "points": points,
        "grille": [{"valeur": v, "y": f"{y(v):.1f}"} for v in (0, 50, 100)],
        "seuils": [
            {"valeur": 35, "y": f"{y(35):.1f}", "label": "orange ≥ 35"},
            {"valeur": 65, "y": f"{y(65):.1f}", "label": "rouge ≥ 65"},
        ],
        "label_y": f"{hauteur - 8}",
        "debut": hist[0]["date"], "fin": hist[-1]["date"],
    }


def _trafic(releve: dict | None) -> dict | None:
    """Les mesures PortWatch : une flotte (un bateau par navire d'avant la crise) et une courbe mensuelle par lieu."""
    if not releve or not releve.get("lieux"):
        return None
    noms = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
    lieux = []
    for x in releve["lieux"]:
        mois: dict[str, list] = {}
        for j, v in x["semaines"]:
            mois.setdefault(j[:7], []).append(v)
        valeurs = [(m, sum(v) / len(v)) for m, v in mois.items()]
        maxi, pas = max(x["avant"], *(v for _, v in valeurs)) * 1.08, 320 / (len(valeurs) - 1)
        points = [{"x": f"{i * pas:.1f}", "gauche": f"{(i - .5) * pas:.1f}", "y": f"{92 - 84 * v / maxi:.1f}", "nombre": f"{v:.1f}".replace(".", ",") if v < 10 else f"{v:.0f}",
                   "mois": f"{noms[int(m[5:]) - 1]} {m[:4]}"} for i, (m, v) in enumerate(valeurs)]
        lieux.append({**x, "points": points, "pas": f"{pas:.1f}", "chemin": "M" + "L".join(f"{p['x']} {p['y']}" for p in points),
                      "y_avant": f"{92 - 84 * x['avant'] / maxi:.1f}", "debut": valeurs[0][0][:4], "fin_an": valeurs[-1][0][:4]})
    bab = next((x for x in lieux if x["cle"] == "bab"), None)
    flotte = [k < round(bab["recent"]) for k in range(max(round(bab["avant"]), round(bab["recent"])))] if bab else []
    return {**releve, "lieux": lieux, "bab": bab, "flotte": flotte}


MOIS_COURTS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")


def _nb(v: float) -> str:
    return f"{v:.1f}".replace(".", ",") if v < 10 else f"{v:.0f}"


def _periode(du, au) -> str:
    if du.month == au.month:
        return f"{du.day} – {au.day} {MOIS_COURTS[au.month - 1]}"
    return f"{du.day} {MOIS_COURTS[du.month - 1]} – {au.day} {MOIS_COURTS[au.month - 1]}"


def _previsions(releve: dict | None, niveau: str | None) -> dict | None:
    """Les trois semaines qui viennent, par lieu : la référence et son intervalle, et en alerte la correction par l'actualité.
    Chaque lieu a son graphique en éventail : les 10 dernières semaines, puis un cône qui s'ouvre avec l'horizon."""
    if not releve or not releve.get("lieux"):
        return None
    import prevision
    lieux = []
    for x in releve["lieux"]:
        try:
            p = prevision.previsions(x["semaines"], niveau)
        except (ValueError, ZeroDivisionError, IndexError, KeyError):
            continue
        if any(h["reference"]["bas"] is None for h in p):
            continue
        passe = x["semaines"][-10:]
        valeurs = [v for _, v in passe] + [h["reference"]["haut"] for h in p] + [h["reference"]["bas"] for h in p] + [h["actualite"]["valeur"] for h in p]
        mini, maxi = min(valeurs), max(valeurs)
        marge = max(maxi - mini, 0.1 * maxi, 0.5) * 0.15          # l'échelle suit les variations, pas le zéro : on lit mieux le cône
        mini, maxi = mini - marge, maxi + marge
        pas = 300 / (len(passe) + 2)
        X = lambda i: 10 + i * pas
        Y = lambda v: 94 - 86 * (v - mini) / (maxi - mini)
        i0, v0 = len(passe) - 1, passe[-1][1]
        trace = lambda pts: "M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in pts)
        futur = [(X(i0 + k + 1), h) for k, h in enumerate(p)]
        corrige = any(h["corrige"] for h in p)
        points = [{"x": f"{X(i):.1f}", "gauche": f"{X(i) - pas / 2:.1f}", "tip": f"Semaine finissant le {j[8:].lstrip('0')} {MOIS_COURTS[int(j[5:7]) - 1]} : {_nb(v)} navires par jour"}
                  for i, (j, v) in enumerate(passe)]
        points += [{"x": f"{a:.1f}", "gauche": f"{a - pas / 2:.1f}", "tip": f"Du {_periode(h['du'], h['au'])} : {_nb(h['reference']['valeur'])} prévus, entre {_nb(h['reference']['bas'])} et {_nb(h['reference']['haut'])}"
                    + (f" ; {_nb(h['actualite']['valeur'])} avec l'actualité" if h["corrige"] else "")} for a, h in futur]
        lieux.append({
            "nom": x["nom"].replace("Détroit de ", ""), "unite": x["unite"], "cle": x["cle"], "pas": f"{pas:.1f}", "points": points,
            "reel": trace([(X(i), Y(v)) for i, (_, v) in enumerate(passe)]),
            "cone": trace([(X(i0), Y(v0))] + [(a, Y(h["reference"]["haut"])) for a, h in futur] + [(a, Y(h["reference"]["bas"])) for a, h in reversed(futur)]) + "Z",
            "ref": trace([(X(i0), Y(v0))] + [(a, Y(h["reference"]["valeur"])) for a, h in futur]),
            "act": trace([(X(i0), Y(v0))] + [(a, Y(h["actualite"]["valeur"])) for a, h in futur]) if corrige else "",
            "x_auj": f"{X(i0):.1f}",
            "horizons": [{"dates": _periode(h["du"], h["au"]), "valeur": _nb(h["reference"]["valeur"]), "bas": _nb(h["reference"]["bas"]), "haut": _nb(h["reference"]["haut"]),
                          "act": _nb(h["actualite"]["valeur"]), "corrige": h["corrige"], "correction": f"{100 * h['actualite']['correction']:+.0f} %".replace("-", "−")} for h in p],
        })
    if not lieux:
        return None
    bab = next((l for l in lieux if l["cle"] == "bab"), lieux[0])
    corr = [h for l in lieux for h in l["horizons"] if h["corrige"]]
    if niveau in ("orange", "rouge"):
        c = next((h["correction"] for h in bab["horizons"] if h["corrige"]), None)
        if c is None:
            phrase = "Alerte en cours, mais aucune prévision passée faite en alerte n'a encore de résultat : la référence reste seule."
        elif abs(float(c.replace("−", "-").rstrip(" %"))) < 6:
            phrase = (f"Alerte {niveau}, mais lors des dernières alertes, le trafic a suivi la moyenne : la correction est faible ({c} à Bab el\u2011Mandeb). "
                      "Une alerte qui dure n'annonce pas forcément une nouvelle chute.")
        else:
            phrase = f"Alerte {niveau} : lors des dernières alertes, la moyenne se trompait d'environ {c} à Bab el\u2011Mandeb. L'agent corrige d'autant."
    else:
        phrase = "Niveau vert : en temps normal, la moyenne des quatre dernières semaines est la meilleure prévision. L'agent ne corrige rien."
    return {"lieux": lieux, "phrase": phrase, "corrige": bool(corr), "niveau": niveau}


# --- Accueil ---------------------------------------------------------------------

def _bilan_equipage(e: dict) -> list[str]:
    """Une ligne par agent : ce qu'il a fait lors de la dernière analyse."""
    evs = ex.evenements(ex.dossier(e["id"]))
    confirmes = sum(1 for ev in evs if ev.get("statut") == "confirme")
    return [
        f"{e['nb_articles']} articles, {ex.nb_medias(e['id'])} médias",
        f"{len(evs)} événements formés",
        f"{confirmes} fait{'s' if confirmes > 1 else ''} confirmé{'s' if confirmes > 1 else ''} sur {len(evs)}",
        f"score {e['score']} sur 100",
        "synthèse rédigée" if ex.etat_final(ex.dossier(e["id"])).get("synthese") else "synthèse non rédigée",
    ]


def _tableau(request) -> dict:
    """Tout ce que montrent l'accueil et les pages des rubriques : la dernière analyse, le trafic, les prévisions."""
    executions = ex.lister()
    for e in executions:
        e["niveau_aff"] = _niveau(e["niveau"])
        e["etat_aff"] = ETATS.get(e["etat"], ETATS["erreur"])
    notees = [e for e in executions if e["score"] is not None and e["etat"] != "en_cours"]
    derniere = next((e for e in notees if not e["incomplet"]), notees[0] if notees else None)

    evenements, scores, trafic, previsions, bilan = [], None, None, None, [""] * len(EQUIPAGE)
    if derniere:
        scores = ex.scores(derniere["id"])
        donnees = ex.detail(derniere["id"])
        evenements, _ = _evenements(donnees, {a["id"]: a for a in donnees["articles"]})
        bilan = _bilan_equipage(derniere)
        trafic = _trafic(donnees["trafic"])
        previsions = _previsions(donnees["trafic"], None if derniere["incomplet"] else derniere["niveau"])
        # La tuile du trafic annonce la même semaine prochaine que le bloc Prévisions (prevision.py)
        semaine = {l["cle"]: l["horizons"][0] for l in (previsions or {}).get("lieux", [])}
        for x in (trafic or {}).get("lieux", []):
            if x.get("prevision") and x["cle"] in semaine:
                x["prevision"] = {**x["prevision"], "bas_txt": semaine[x["cle"]]["bas"], "haut_txt": semaine[x["cle"]]["haut"]}
    hist = ex.historique()
    # Une analyse incomplète n'annonce pas la couleur : la scène reste dans la brume
    meteo = _meteo(derniere["niveau"] if derniere and not derniere["incomplet"] else None)
    if derniere and derniere["incomplet"]:
        meteo["phrase"] = ("La dernière analyse a été coupée avant la fin : son score ne reflète qu'une partie "
                           "des articles.")
    precedente = next((e for e in notees if derniere and e["id"] < derniere["id"] and not e["incomplet"]), None)
    contexte = {
        "executions": executions,
        "changements": moteur.changements(derniere["id"], precedente["id"]) if derniere and precedente and not derniere["incomplet"] else None,
        "fourchette": (scores or {}).get("fourchette"),
        "signature": ex.lire_validation(derniere["id"]).get("signature") if derniere else None,
        "derniere": derniere,
        "meteo": meteo,
        "score_css": f"{scores['global']:.1f}" if scores else "0",
        "barres": _barres(scores),
        "evenements": evenements,
        "trafic": trafic,
        "previsions": previsions,
        "reperes": carte.reperes(evenements[:12]),
        "carte": carte,
        "equipage": [{**a, "bilan": b} for a, b in zip(EQUIPAGE, bilan)],
        "graph": _graphique(hist),
        "historique": list(reversed(hist)),
        "min_sources": ex.AGENT.MIN_SOURCES,
        "direct": next((e["id"] for e in executions if e["etat"] == "en_cours"), None),
        "erreur": request.GET.get("erreur", ""),
        **_formulaire(request),
    }
    return contexte


# Les pages des rubriques : intitulé, phrase, morceau de page, et ce qu'on dit quand il n'y a encore rien à montrer
PAGES = {
    "maintenant": {"titre": "En ce moment", "surtitre": "Le port à l'instant", "gabarit": "suivi/_maintenant.html",
                   "phrase": "Le temps et la mer au port, ce qui a changé depuis la dernière analyse, et vos questions à la Vigie."},
    "detroit": {"titre": "Le détroit sous surveillance", "surtitre": "Bab el-Mandeb et le golfe d'Aden", "gabarit": "suivi/_detroit.html",
                "phrase": "Où se passent les faits relevés, et ce que pèse chaque catégorie dans le score."},
    "les_navires": {"titre": "Les navires", "surtitre": "Trafic mesuré par satellite", "gabarit": "suivi/_trafic.html",
                    "vide": "Les mesures de trafic apparaîtront après la première analyse."},
    "previsions": {"titre": "Les trois prochaines semaines", "surtitre": "Prévisions", "gabarit": "suivi/_prevoir.html",
                   "phrase": "Combien de navires par jour à Djibouti et à Bab el-Mandeb, avec la marge d'erreur.",
                   "vide": "Les prévisions apparaîtront après la première analyse."},
    "evenements": {"titre": "Les événements", "surtitre": "La dernière analyse", "gabarit": "suivi/_evenements.html",
                   "phrase": "Chaque fait relevé dans la presse, rangé dans son conteneur.",
                   "vide": "Aucun événement pour l'instant : lancez l'équipage pour une première analyse."},
    "journal": {"titre": "Journal de bord", "surtitre": "Toutes les analyses", "gabarit": "suivi/_journal.html",
                "phrase": "Le score analyse après analyse, et chaque sortie de l'équipage."},
}
COULEURS = {"maintenant": ("var(--lagon)", "#fff"), "detroit": ("var(--corail)", "#fff"), "les_navires": ("#1f5f8b", "#fff"),
            "previsions": ("var(--soleil)", "var(--encre)"), "evenements": ("#2f7d4f", "#fff"), "epreuve": ("#5b4a8b", "#fff"),
            "journal": ("var(--fond)", "#fff")}


def _salles(t: dict) -> list[dict]:
    """Les tuiles du tableau de bord, chacune avec une phrase tirée des données du moment."""
    d, ch, tr, pr = t["derniere"], t["changements"], (t["trafic"] or {}).get("bab"), (t["previsions"] or {}).get("lieux")
    h = pr[0]["horizons"][0] if pr and pr[0].get("horizons") else None
    resumes = {
        "maintenant": f"{ch['nb']} nouveau{'x' if ch['nb'] > 1 else ''} fait{'s' if ch['nb'] > 1 else ''} depuis la dernière fois" if ch else "Météo, mer et image satellite du port",
        "detroit": f"Score {str(d['score']).replace('.', ',')} sur 100, niveau {d['niveau_aff']['label'].lower()}" if d and d.get("niveau_aff") else "La carte de la crise",
        "les_navires": f"{tr['recent_txt']} navires par jour à Bab el-Mandeb" if tr else "Le trafic mesuré par satellite",
        "previsions": f"{pr[0]['nom']} : {h['valeur']} par jour ({h['dates']})" if h else "Les trois prochaines semaines",
        "evenements": f"{len(t['evenements'])} faits relevés dans la dernière analyse" if t["evenements"] else "Les faits de la dernière analyse",
        "epreuve": "La crise de 2023 rejouée, semaine après semaine",
        "journal": f"{len(t['executions'])} analyse{'s' if len(t['executions']) > 1 else ''} de l'équipage",
    }
    return [{**l, "resume": resumes[l["nom"]], "couleur": COULEURS[l["nom"]][0], "encre": COULEURS[l["nom"]][1]}
            for l in contexte.liens() if l["nom"] != "accueil"]


def accueil(request):
    t = _tableau(request)
    return render(request, "suivi/accueil.html", {**t, "salles": _salles(t)})


def page(request, nom: str):
    """Une rubrique sur sa propre page : un bandeau de mer, le morceau de page, et les pages voisines."""
    t = _tableau(request)
    p = dict(PAGES[nom])
    if nom == "les_navires" and t["trafic"]:
        p["phrase"] = t["trafic"].get("titre", "")
    vide = {"les_navires": not (t["trafic"] or {}).get("bab"), "previsions": not t["previsions"], "evenements": not t["evenements"]}
    if vide.get(nom):
        p["gabarit"] = None
    tous = contexte.liens(nom)
    k = next(i for i, l in enumerate(tous) if l["nom"] == nom)
    return render(request, "suivi/page.html", {**t, "page": p, "precedente": tous[k - 1] if k else None,
                                                "suivante": tous[k + 1] if k + 1 < len(tous) else None})


def navires(request):
    """Fragment de page : le plan du port et les navires présents. Chargé par la carte quand elle s'affiche."""
    n = ex.navires_au_port()
    places = carte.placer(n["presents"], n["sans_nom"])
    for i, p in enumerate(places):
        p["numero"] = i + 1
    return render(request, "suivi/_navires.html", {
        "carte": carte, "navires": n, "places": places, "nommes": [p for p in places if p["nom"]]})


def capteurs(request):
    """Fragment de page : météo, mer et image satellite du port. Chargé après la page, pour ne pas la ralentir."""
    c = moteur.capteurs()
    if c.get("meteo"):
        d = c["meteo"]["direction"]
        c["meteo"]["direction"] = f"d'{d}" if d[0] in "eo" else f"du {d}"
        for j in c["meteo"]["prevision"]:
            j["jour"] = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")[datetime.fromisoformat(j["date"]).weekday()]
    return render(request, "suivi/_capteurs.html", {"c": c})


def satellite(request):
    c = moteur.capteurs().get("satellite")
    chemin = ex.AGENT_DIR / "rapports" / "capteurs" / c["fichier"] if c else None
    if not chemin or not chemin.exists():
        raise Http404("Image indisponible")
    return FileResponse(chemin.open("rb"), content_type="image/jpeg")


def question(request):
    """« Demander à la Vigie » : les faits de la dernière analyse qui répondent à une question."""
    if settings.EN_LIGNE and not settings.OLLAMA_DISTANT:
        return JsonResponse({"erreur": "Sur la version en ligne, cette fonction demande les modèles locaux : allumez le tunnel vers le PC du projet."})
    q = request.GET.get("q", "").strip()[:200]
    ident = next((e["id"] for e in ex.lister() if e["score"] is not None and not e["incomplet"]), None)
    if len(q) < 3 or not ident:
        return JsonResponse({"erreur": "Posez une question, par exemple : que font les pirates ?"})
    r = moteur.repondre(ident, q)
    for f in r.get("faits", []):
        f["adresse"] = f"{reverse('execution', args=[ident])}#evt-{f['numero']}"
        f["statut_label"] = STATUTS.get(f["statut"], {}).get("label", "")
    return JsonResponse(r)


def epreuve(request):
    """L'agent à l'épreuve : la crise de 2023 rejouée, la stabilité du niveau, les mesures des modèles."""
    p = moteur.preuves()
    rejeu = p["rejeu"] or {"semaines": []}
    mois = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
    maxi = max((s["navires"] for s in rejeu["semaines"]), default=1) * 1.1
    for k, s in enumerate(rejeu["semaines"]):
        s.update(k=k, jour=f"{int(s['debut'][8:])} {mois[int(s['debut'][5:7]) - 1]} {s['debut'][:4]}", hauteur=f"{max(2, s['score']):.1f}", y=f"{100 - 100 * s['navires'] / maxi:.2f}",
                 x=f"{(k + .5) * 100 / len(rejeu['semaines']):.3f}", niveau_aff=_niveau(s["niveau"]), navires_txt=f"{s['navires']:.0f}")
    grille = lambda cas: [{"jours": j, "cases": [{**c, "aff": _niveau(c["niveau"])} for c in cas if c["jours"] == j]} for j in sorted({c["jours"] for c in cas})]
    return render(request, "suivi/epreuve.html", {
        "meteo": {"mer": "vert"}, "rejeu": rejeu["semaines"], "chemin": "M" + " L".join(f"{s['x']} {s['y']}" for s in rejeu["semaines"]),
        "avant": grille(p["avant"] or []), "apres": grille(p["apres"] or []), "mesures": p["mesures"], "medias": (1, 3, 5, 10), **_formulaire(request)})


# --- Connexion ---------------------------------------------------------------------------------

def _suivant(request) -> str:
    """Où revenir après la connexion : seulement une adresse de ce site."""
    s = request.POST.get("suivant") or request.GET.get("suivant") or "/"
    return s if s.startswith("/") and not s.startswith("//") else "/"


def connexion(request):
    erreur = ""
    if request.method == "GET" and getattr(request, "compte", None) is not None and comptes.actifs():
        return redirect(_suivant(request))   # déjà à bord
    if request.method == "POST":
        c = comptes.verifier(request.POST.get("identifiant", ""), request.POST.get("mot_de_passe", ""))
        if c:
            r = redirect(_suivant(request))
            comptes.poser_cookie(r, c)
            return r
        erreur = "Identifiant ou mot de passe incorrect."
    return render(request, "suivi/connexion.html", {"erreur": erreur, "suivant": _suivant(request), "meteo": {"mer": "brume"},
                                                    "sans_comptes": not comptes.comptes()})


@require_POST
def deconnexion(request):
    r = redirect("connexion")
    r.delete_cookie(comptes.COOKIE)
    return r


def _signature(request, ident: str, scores: dict | None, validation: dict) -> dict:
    """Qui peut signer cette analyse, et pourquoi pas."""
    agent = ((ex.etat_final(ex.dossier(ident)).get("scores") or ex._lire_json(ex.dossier(ident) / "scores.json")) or {}).get("niveau")
    niveau = comptes.niveau_exige(agent, (validation.get("scores") or scores or {}).get("niveau"))
    ok, raison = comptes.peut_signer(request.compte, niveau, validation)
    return {"permise": ok, "raison": raison, "niveau": niveau, "visa": validation.get("visa")}


def sante(request):
    """État d'Ollama, demandé par la fenêtre de lancement."""
    return JsonResponse(ex.sante_ollama())


@require_POST
@comptes.exige("lancer")
def lancer(request):
    fournisseur = request.POST.get("fournisseur", ex.AGENT.FOURNISSEUR)
    if fournisseur not in _choix():
        fournisseur = _choix()[0]

    def entier(nom: str, defaut: int, mini: int, maxi: int) -> int:
        try:
            return min(maxi, max(mini, int(request.POST.get(nom, defaut))))
        except (TypeError, ValueError):
            return defaut

    try:
        ident = ex.lancer(
            jours=entier("jours", ex.AGENT.JOURS, 1, 30),
            min_sources=entier("min_sources", ex.AGENT.MIN_SOURCES, 1, 10),
            sans_gdelt="sans_gdelt" in request.POST,
            sans_relance="sans_relance" in request.POST,
            collecte_seule="collecte_seule" in request.POST,
            fournisseur=fournisseur,
        )
    except RuntimeError as exc:
        return redirect(f"{reverse('accueil')}?{urlencode({'erreur': str(exc)})}")
    return redirect("execution", ident=ident)


@require_POST
@comptes.exige("arreter")
def arreter(request, ident: str):
    ex.arreter(ident)
    return redirect("execution", ident=ident)


# --- Détail d'une exécution ------------------------------------------------------

def _evenements(donnees: dict, par_id: dict, min_sources: int | None = None) -> tuple[list[dict], dict]:
    categories = {k: v[0] for k, v in ex.AGENT.CATEGORIES.items()}
    seuil = min_sources or ex.AGENT.MIN_SOURCES
    affectation: dict[int, int] = {}
    resultat = []
    for numero, ev in enumerate(donnees["evenements"], 1):
        reprises = set(ev.get("reprises", []))
        relance = ev.get("relance") or {}
        ajouts = set(relance.get("ajouts", []))
        liste, liens = [], {}
        for i in ev.get("articles", []):
            a = par_id.get(i)
            if a is None:
                continue
            affectation.setdefault(i, numero)
            notes = []
            if i in reprises:
                notes.append("reprise mot pour mot, non comptée")
            if a["domaine"] in ex.AGENT.AGREGATEURS:
                notes.append("agrégateur ou réseau social, non compté")
            if i in ajouts:
                notes.append("trouvé par la relance")
            liste.append({**a, "notes": notes, "date_courte": a["date"][:10]})
            if a["domaine"] in ev.get("sources", []) and a["domaine"] not in liens:
                liens[a["domaine"]] = a["url"]
        resultat.append({
            **ev,
            "numero": numero,
            "categorie_label": categories.get(ev.get("categorie"), ev.get("categorie")),
            "proximite_label": PROXIMITE.get(ev.get("proximite"), ev.get("proximite")),
            "langues_label": ", ".join(LANGUES[lg] for lg in ev.get("langues", []) if lg in LANGUES and lg != "fr"),
            "effet_label": EFFET.get(ev.get("effet"), ev.get("effet")),
            "statut_aff": STATUTS.get(ev.get("statut")),
            "verrous": [k < ev.get("nb_sources", 0) for k in range(seuil)],  # un verrou par média exigé
            "liste_articles": liste,
            "liens_sources": list(liens.items()),
            "relance": relance,
        })
    ordre = {"risque": 2, "opportunite": 1}
    resultat.sort(key=lambda e: (e.get("poids") or 0, ordre.get(e.get("effet"), 0), e.get("nb_sources", 0)), reverse=True)
    return resultat, affectation


def _appels(trace: list[dict]) -> list[dict]:
    appels = []
    for numero, t in enumerate(trace, 1):
        appels.append({
            **t,
            "numero": numero,
            "heure": t.get("horodatage", "")[11:19],
            "sortie_json": json.dumps(t["sortie"], ensure_ascii=False, indent=2) if "sortie" in t else "",
            # Repli serveur d'Anthropic : un autre modèle a répondu (Gemini renvoie juste une version)
            "repli": t.get("fournisseur", "claude") == "claude" and t.get("modele_servi")
                     and t.get("modele_servi") != t.get("modele"),
        })
    return appels


def _etapes(prog: dict) -> list[dict]:
    """Les cinq agents et ce que chacun fait en ce moment."""
    etapes = []
    for i, (libelle, agent) in enumerate(zip(prog["etapes"], EQUIPAGE), 1):
        if i < prog["etape"] or prog["etat"] == "termine" and i <= prog["etape"]:
            etat = "fait"
        elif i == prog["etape"] and prog["etat"] == "en_cours":
            etat = "actif"
        elif i == prog["etape"] and prog["etat"] in ("erreur", "interrompu"):
            etat = "echec"
        else:
            etat = "a_venir"
        etapes.append({**agent, "numero": i, "libelle": libelle, "etat": etat, "etat_agent": ETAT_AGENT[etat]})
    return etapes


def _rejeu(journal: str) -> list[list[str]]:
    """Les lignes du journal rangées par étape, pour rejouer l'exécution à l'écran."""
    etapes: list[list[str]] = [[] for _ in EQUIPAGE]
    courante = None
    for ligne in journal.splitlines():
        titre = re.match(r"^([1-5])/5 ", ligne)
        if titre:
            courante = int(titre.group(1)) - 1
        elif courante is not None and ligne.strip():
            etapes[courante].append(re.sub(r"\s{2,}", " : ", ligne.strip())[:110])
    return etapes


def execution(request, ident: str):
    donnees = ex.detail(ident)
    prog = ex.progression(ident)
    articles = donnees["articles"]
    par_id = {a["id"]: a for a in articles}
    min_sources = prog.get("options", {}).get("min_sources", ex.AGENT.MIN_SOURCES)
    evenements, affectation = _evenements(donnees, par_id, min_sources)
    appels = _appels(donnees["trace"])

    liste_articles = [
        {**a, "evenement": affectation.get(a["id"]), "date_courte": a["date"][:16].replace("T", " ")}
        for a in sorted(articles, key=lambda a: a["date"], reverse=True)
    ]
    for ev in evenements:
        ev["decision"] = donnees["validation"]["decisions"].get(str(ev["numero"]), "")
    comptes_statut = {}
    for ev in evenements:
        if ev.get("statut_aff"):
            cle = ev["statut_aff"]["label"]
            comptes_statut[cle] = comptes_statut.get(cle, 0) + 1

    avertissements = prog.get("avertissements") or donnees["meta"].get("avertissements") or []
    incomplet = bool(donnees["scores"]) and (prog["etat"] in ("erreur", "interrompu") or bool(avertissements))
    niveau = donnees["scores"]["niveau"] if donnees["scores"] else None
    contexte = {
        "ident": ident,
        "date": ex.date_affichee(ident),
        "prog": prog,
        "etat_aff": ETATS.get(prog["etat"], ETATS["erreur"]),
        "etapes": _etapes(prog),
        "meteo": _meteo(None if incomplet else niveau),
        "niveau": _niveau(niveau),
        "incomplet": incomplet,
        "avertissements": avertissements,
        "scores": donnees["scores"],
        "barres": _barres(donnees["scores"]),
        "synthese": donnees["synthese"],
        "evenements": evenements,
        "reperes": carte.reperes(evenements),
        "carte": carte,
        "comptes_statut": comptes_statut,
        "appels": appels,
        "tokens_entree": sum(a.get("tokens_entree") or 0 for a in appels),
        "tokens_sortie": sum(a.get("tokens_sortie") or 0 for a in appels),
        "duree_modele": round(sum(a.get("duree_s") or 0 for a in appels)),
        "articles": liste_articles,
        "nb_medias": len({a["domaine"] for a in articles if a["domaine"] not in ex.AGENT.AGREGATEURS}),
        "nb_ignores": sum(1 for a in liste_articles if a["evenement"] is None) if evenements else None,
        "journal": donnees["journal"],
        "rejeu": _rejeu(donnees["journal"]),
        "rapport_html": donnees["rapport_html"],
        "fourchette": (donnees["scores"] or {}).get("fourchette"),
        "souvenirs": sorted(donnees["souvenirs"] or [], key=lambda f: -(f.get("poids") or 0)),
        "capteurs": donnees["capteurs"],
        "validation": donnees["validation"],
        "signature_etat": _signature(request, ident, donnees["scores"], donnees["validation"]) if donnees["scores"] else None,
        "controle": moteur.CONTROLE,
        "bulletin": moteur.bulletin(ident, min_sources) if prog["etat"] == "termine" else [],
        "arretable": ex.arretable(ident),
        "min_sources": min_sources,
        **ex.compteurs(ident),
        **_formulaire(request),
    }
    return render(request, "suivi/execution.html", contexte)


def briefing(request, ident: str):
    """Les événements en plein écran, un par un : pour présenter la situation à l'oral."""
    donnees = ex.detail(ident)
    prog = ex.progression(ident)
    evenements, _ = _evenements(donnees, {a["id"]: a for a in donnees["articles"]})
    incomplet = prog["etat"] != "termine" or bool(prog.get("avertissements"))
    return render(request, "suivi/briefing.html", {
        "ident": ident, "date": ex.date_affichee(ident), "scores": donnees["scores"], "incomplet": incomplet,
        "meteo": _meteo(donnees["scores"]["niveau"] if donnees["scores"] and not incomplet else None),
        "evenements": evenements[:10], "trafic": _trafic(donnees["trafic"]), "synthese": donnees["synthese"], "min_sources": ex.AGENT.MIN_SOURCES,
    })


def fiche(request, ident: str):
    """La situation en une page A4, à imprimer ou à enregistrer en PDF."""
    donnees = ex.detail(ident)
    if not donnees["scores"]:
        raise Http404("Analyse sans score")
    min_sources = donnees["meta"].get("min_sources", ex.AGENT.MIN_SOURCES)
    evenements, _ = _evenements(donnees, {a["id"]: a for a in donnees["articles"]}, min_sources)
    refuses = {int(n) for n, d in donnees["validation"]["decisions"].items() if d == "refuse"}
    return render(request, "suivi/fiche.html", {
        "ident": ident, "date": ex.date_affichee(ident), "scores": donnees["scores"], "niveau": _niveau(donnees["scores"]["niveau"]), "meteo": _meteo(donnees["scores"]["niveau"]),
        "barres": _barres(donnees["scores"]), "synthese": donnees["synthese"], "trafic": _trafic(donnees["trafic"]), "capteurs": donnees["capteurs"],
        "evenements": [ev for ev in evenements if ev["numero"] not in refuses and ev.get("statut") != "non_confirme"][:7], "signature": donnees["validation"].get("signature"),
        "nb_articles": len(donnees["articles"]), "nb_medias": ex.nb_medias(ident), "min_sources": min_sources,
    })


def _bilan_validation(v: dict) -> dict:
    s = v.get("scores") or {}
    return {"ok": True, "score": s.get("global"), "niveau": _niveau(s.get("niveau")), "fourchette": s.get("fourchette"), "decisions": v["decisions"], "signature": v.get("signature")}


@require_POST
@comptes.exige("decider")
def decider(request, ident: str):
    try:
        return JsonResponse(_bilan_validation(moteur.decider(ident, int(request.POST.get("numero", 0)), request.POST.get("decision", ""))))
    except ValueError as exc:
        return JsonResponse({"ok": False, "erreur": str(exc)}, status=400)


@require_POST
@comptes.exige("signer_vert")
def signer(request, ident: str):
    c = request.compte
    if "rouvrir" in request.POST:
        if not comptes.droits(c)["rouvrir"]:
            return render(request, "suivi/refus.html", {"message": "Seul un validateur peut rouvrir une analyse signée."}, status=403)
        moteur.rouvrir(ident)
        return redirect(reverse("execution", args=[ident]) + "#validation")
    v = ex.lire_validation(ident)
    s = _signature(request, ident, ex.scores(ident), v)
    if not s["permise"]:
        return render(request, "suivi/refus.html", {"message": s["raison"]}, status=403)
    # Avec des comptes, on signe sous son nom ; sur le poste unique, on tape son nom
    nom, fonction = (request.POST.get("nom", "").strip(), request.POST.get("fonction", "").strip()) if c is comptes.POSTE_LOCAL else (c.nom, c.fonction or c.role_label)
    if nom and len(request.POST.getlist("coche")) == len(moteur.CONTROLE):
        moteur.signer(ident, nom, fonction, request.POST.getlist("coche"), request.POST.get("remarque", "").strip(),
                      identifiant=c.identifiant, double=s["niveau"] == "rouge")
    return redirect(reverse("execution", args=[ident]) + "#validation")


def statut(request, ident: str):
    """Interrogé toutes les 2 s par la page d'une exécution en cours."""
    prog = ex.progression(ident)
    debut = prog.get("debut")
    ecoule = None
    if debut:
        ecoule = int((datetime.now(timezone.utc) - datetime.fromisoformat(debut)).total_seconds())
    return JsonResponse({
        "etat": prog["etat"], "etape": prog["etape"], "total": prog["total"],
        "libelle": prog.get("libelle", ""), "message": prog.get("message", ""), "ecoule_s": ecoule,
        "agents": [e["etat"] for e in _etapes(prog)],
        "journal": ex.journal(ident, dernieres_lignes=80),
        **ex.compteurs(ident),
    })


def rapport_html(request, ident: str):
    chemin = ex.dossier(ident) / "rapport.html"
    if not chemin.exists():
        raise Http404("Rapport pas encore généré")
    return FileResponse(chemin.open("rb"), content_type="text/html; charset=utf-8")


# --- L'application Android : la version publiée, le fichier, et la page pour l'installer -----------------

def version_publiee() -> dict | None:
    """La dernière version de l'APK, écrite par publier_apk.py dans telechargement/version.json."""
    f, apk = settings.TELECHARGEMENT_DIR / "version.json", settings.TELECHARGEMENT_DIR / "vigie_djibouti.apk"
    if not f.exists() or not apk.exists():
        return None
    v = json.loads(f.read_text(encoding="utf-8"))
    v["taille"] = f"{apk.stat().st_size / 1e6:.1f} Mo".replace(".", ",")
    return v


def apk(request):
    """Le fichier d'installation : un téléphone Android l'installe par-dessus la version précédente."""
    f = settings.TELECHARGEMENT_DIR / "vigie_djibouti.apk"
    if not f.exists():
        raise Http404("Pas encore d'application publiée")
    return FileResponse(f.open("rb"), as_attachment=True, filename="Vigie_Djibouti.apk", content_type="application/vnd.android.package-archive")


def application(request):
    """Installer l'application : le QR code de l'APK, celui du site, et la marche à suivre."""
    return render(request, "suivi/application.html", {"version": version_publiee(), "meteo": {"mer": "vert"}})
