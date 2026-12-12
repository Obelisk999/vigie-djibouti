"""Règle des 5 sources : comptage des médias indépendants et relance ciblée sous le seuil."""

from __future__ import annotations

import config
import medias
import score
from collecte import Article, recherche_ciblee


def sources_independantes(ev: dict, par_id: dict[int, Article]) -> list[str]:
    """Médias distincts qui rapportent l'événement, hors agrégateurs, blogs et dépêches recopiées (voir medias.py)."""
    domaines, titres, reprises = [], [], []
    for a in sorted((par_id[i] for i in ev["articles"] if i in par_id), key=lambda a: a.date):
        if not medias.compte(a.domaine) or a.domaine in domaines:
            continue
        if any(medias.meme_depeche(a.titre, t) for t in titres):
            reprises.append(a.id)
            continue
        domaines.append(a.domaine)
        titres.append(a.titre)
    ev["reprises"] = reprises
    # Il faut deux médias pour dire qu'un fait est encore d'actualité : un article isolé ne rajeunit pas une vieille crise
    dernier: dict[str, str] = {}
    for i in ev["articles"]:
        if i in par_id and medias.compte(par_id[i].domaine):
            dernier[par_id[i].domaine] = max(dernier.get(par_id[i].domaine, ""), par_id[i].date[:10])
    dates = sorted(dernier.values(), reverse=True) or [ev.get("date", "")]
    ev["vu_le"] = max(dates[1], ev.get("vu_memoire", "")) if len(dates) > 1 else ev.get("vu_memoire") or dates[0]
    return domaines


def statut(nb_sources: int, contradiction: str) -> str:
    if contradiction.strip():
        return "contradictoire"
    if nb_sources >= config.MIN_SOURCES:
        return "confirme"
    if nb_sources >= min(config.SEUIL_PARTIEL, config.MIN_SOURCES):
        return "partiel"
    return "non_confirme"


def evaluer(evenements: list[dict], par_id: dict[int, Article]) -> None:
    for ev in evenements:
        # Les médias vus aujourd'hui, puis ceux que l'agent a déjà vus sur le même fait (memoire.py)
        ev["sources"] = list(dict.fromkeys([*sources_independantes(ev, par_id), *ev.get("sources_memoire", [])]))
        ev["nb_sources"] = len(ev["sources"])
        ev["statut"] = statut(ev["nb_sources"], ev.get("contradiction", ""))


def relancer(evenements: list[dict], articles: list[Article], jours: int, confirmer) -> None:
    """Pour les événements sous le seuil, cherche d'autres médias puis fait confirmer par le LLM.

    `confirmer(evenement, candidats) -> {"confirment": [...], "contredisent": [...], "desaccord": str}`
    Les nouveaux articles retenus sont ajoutés à `articles` avec un nouvel identifiant.
    """
    par_id = {a.id: a for a in articles}
    a_verifier = sorted(
        # Au moins 5 médias, même si l'on en demande moins : sinon une règle plus souple donnerait un score plus bas
        (ev for ev in evenements if ev["nb_sources"] < max(config.MIN_SOURCES, score.PLEINE_CONFIANCE)),
        key=lambda ev: ev["gravite"],
        reverse=True,
    )[: config.MAX_RELANCES]

    prochain_id = max(par_id, default=-1) + 1
    for ev in a_verifier:
        print(f"\n  Relance ({ev['nb_sources']} sources) : {ev['titre']}")
        deja = set(ev["sources"])
        candidats = [
            a for a in recherche_ciblee(ev["requete_verification"], jours, ev.get("requete_fr"), ev.get("requetes_autres"))
            if a.domaine not in deja and a.domaine not in config.AGREGATEURS
        ][: config.MAX_CANDIDATS]
        if not candidats:
            print("    aucun nouveau média trouvé")
            ev["relance"] = {"requete": ev["requete_verification"], "candidats": 0, "ajouts": []}
            continue
        for a in candidats:
            a.id = prochain_id
            prochain_id += 1
        verdict = confirmer(ev, candidats)
        retenus = {a.id: a for a in candidats}
        for i in verdict["confirment"] + verdict["contredisent"]:
            if i in retenus and i not in par_id:
                articles.append(retenus[i])
                par_id[i] = retenus[i]
        ajouts = [i for i in verdict["confirment"] if i in retenus]
        ev["articles"] += ajouts
        ev["relance"] = {"requete": ev["requete_verification"], "candidats": len(candidats), "ajouts": ajouts}
        if verdict["contredisent"] and verdict["desaccord"].strip():
            ev["contradiction"] = (ev.get("contradiction", "") + " " + verdict["desaccord"]).strip()
        avant = ev["nb_sources"]
        evaluer([ev], par_id)
        print(f"    {avant} -> {ev['nb_sources']} sources, statut : {ev['statut']}")
