"""Agent d'état de situation du port de Djibouti.

Usage :
    python main.py                      # exécution complète (collecte, analyse, vérification, rapport)
    python main.py --collecte-seule     # collecte et comptage des médias, sans appel au LLM
    python main.py --jours 3 --sans-relance

Chaque étape écrit ses résultats dans le dossier de l'exécution dès qu'elle se termine
(progression.json, articles.json, evenements.json, scores.json, trace.jsonl), ce qui permet
à l'interface web de suivre l'agent en direct.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import capteurs
import config
import collecte
import memoire
import portwatch
from rapport import ecrire_json

RACINE = Path(__file__).resolve().parent / "rapports"

ETAPES = [
    "Collecte des articles",
    "Regroupement en événements (LLM)",
    "Vérification : règle des sources",
    "Score de risque",
    "Synthèse et rapport",
]


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Progression:
    """Tient à jour progression.json, lu par l'interface web."""

    def __init__(self, dossier: Path, options: dict):
        self.fichier = dossier / "progression.json"
        self.depart = time.monotonic()
        self.etat = {"debut": _maintenant(), "maj": _maintenant(), "options": options, "etapes": ETAPES, "pid": os.getpid(),
                     "durees": {}, "avertissements": [], "etape": 0, "total": len(ETAPES), "libelle": "Démarrage", "etat": "en_cours", "message": ""}
        self._ecrire()

    def _ecrire(self) -> None:
        self.etat["maj"] = _maintenant()
        ecrire_json(self.fichier, self.etat)

    def _chronometrer(self) -> None:
        """Note le temps passé dans l'étape qui se termine."""
        t = time.monotonic()
        if self.etat["etape"]:
            self.etat["durees"][str(self.etat["etape"])] = round(t - self.depart)
        self.depart = t

    def etape(self, n: int, message: str = "") -> None:
        self._chronometrer()
        self.etat.update(etape=n, libelle=ETAPES[n - 1], message=message)
        self._ecrire()
        print(f"\n{n}/{len(ETAPES)} {ETAPES[n - 1]}", flush=True)

    def message(self, message: str) -> None:
        self.etat["message"] = message
        self._ecrire()
        print(f"    {message}", flush=True)

    def detail(self, message: str) -> None:
        """Avancement fin (modèle en train d'écrire) : affiché dans l'interface, pas dans le journal."""
        self.etat["message"] = message
        self._ecrire()

    def avertir(self, avertissements: list[str]) -> None:
        self.etat["avertissements"] = list(avertissements)
        self._ecrire()

    def terminer(self, message: str = "") -> None:
        self._chronometrer()
        self.etat.update(etat="termine", message=message, fin=_maintenant())
        self._ecrire()

    def erreur(self, message: str) -> None:
        self._chronometrer()
        self.etat.update(etat="erreur", message=message, fin=_maintenant())
        self._ecrire()
        print(f"\nERREUR : {message}", file=sys.stderr, flush=True)


def sauver_faits(dossier: Path, evenements: list[dict]) -> None:
    """Les clés qui commencent par « _ » ne servent qu'à l'analyse en cours."""
    ecrire_json(dossier / "evenements.json", [{k: v for k, v in ev.items() if not k.startswith("_")} for ev in evenements])


def executer(args, dossier: Path, horodatage: datetime, suivi: Progression) -> int:
    suivi.etape(1, f"fenêtre de {args.jours} jours")
    articles = collecte.collecter(args.jours)
    for i, a in enumerate(articles):
        a.id = i
    medias = Counter(a.domaine for a in articles if a.domaine not in config.AGREGATEURS)
    ecrire_json(dossier / "articles.json", [a.to_dict() for a in articles])
    trafic = portwatch.relever()
    ecrire_json(dossier / "portwatch.json", trafic)
    releve = capteurs.relever()
    ecrire_json(dossier / "capteurs.json", releve)
    for a in releve["alertes"]:
        print(f"    Capteur : {a['texte']}", flush=True)
    suivi.message(f"{len(articles)} articles uniques, {len(medias)} médias distincts"
                  + (", trafic PortWatch relevé" if trafic["lieux"] else ", PortWatch indisponible"))

    if args.collecte_seule:
        print("\nMédias les plus présents :")
        for dom, n in medias.most_common(15):
            print(f"  {n:>3}  {dom}")
        suivi.terminer(f"Collecte seule : {len(articles)} articles, {len(medias)} médias")
        return 0

    import referentiel
    import analyse  # importé ici pour que --collecte-seule marche sans SDK ni clé
    import rapport
    import score
    import verification

    rapide = None
    if config.FOURNISSEUR == "local" and args.mode == "rapide":
        import rapide

    analyse.AVERTISSEMENTS.extend(collecte.AVERTISSEMENTS)
    analyse.TRACE = dossier / "trace.jsonl"
    analyse.SUIVI = suivi.detail
    try:
        suivi.etape(2, f"comparaison des titres de {len(articles)} articles" if rapide
                    else f"{config.modele_actif()} lit {min(len(articles), config.MAX_ARTICLES_LLM)} articles")
        evenements = (rapide or analyse).extraire_evenements(articles)
        sauver_faits(dossier, evenements)
        suivi.avertir(analyse.AVERTISSEMENTS)
        suivi.message(f"{len(evenements)} événements")

        suivi.etape(3, f"au moins {config.MIN_SOURCES} médias indépendants par fait")
        par_id = {a.id: a for a in articles}
        verification.evaluer(evenements, par_id)
        sauver_faits(dossier, evenements)
        if not args.sans_relance:
            verification.relancer(evenements, articles, args.jours, (rapide or analyse).confirmer)
            ecrire_json(dossier / "articles.json", [a.to_dict() for a in articles])
            sauver_faits(dossier, evenements)
        par_id = {a.id: a for a in articles}     # la relance a pu ajouter des articles
        souvenirs = memoire.rappeler(evenements, par_id, horodatage.date())
        verification.evaluer(evenements, par_id)
        if souvenirs:
            suivi.message(f"{len(souvenirs)} faits encore en cours retrouvés dans la mémoire de l'agent")
        compte = Counter(ev["statut"] for ev in evenements)
        suivi.message(", ".join(f"{rapport.STATUTS[s]} : {n}" for s, n in compte.items()))

        suivi.etape(4)
        portwatch.confronter(evenements, trafic)
        # Les navires (PortWatch) et les capteurs (météo, mer, séismes) peuvent aggraver le score de la presse
        scores = score.calculer(evenements + souvenirs, {"lieux": trafic["lieux"] + releve["alertes"]})
        ecrire_json(dossier / "scores.json", scores)
        ecrire_json(dossier / "souvenirs.json", souvenirs)
        sauver_faits(dossier, evenements)
        f = scores["fourchette"]
        suivi.message(f"score global {scores['global']}/100, niveau {scores['niveau'].upper()}, entre {f['bas']} et {f['haut']} "
                      f"selon les hypothèses : niveau {'solide' if f['solide'] else 'fragile'}")

        suivi.etape(5, f"{config.modele_actif()} rédige la synthèse")
        if rapide:
            synthese = rapide.rediger(evenements, scores)
            sauver_faits(dossier, evenements)
            suivi.avertir(analyse.AVERTISSEMENTS)
        else:
            synthese = analyse.synthetiser(
                [ev for ev in evenements if ev["statut"] != "non_confirme"], scores)
        if trafic["phrase"]:
            synthese["synthese"] = f"{synthese['synthese'].rstrip()} {trafic['phrase']}"
        portwatch.confronter(evenements, trafic)  # les titres viennent d'être traduits
    except Exception as exc:
        message = analyse.message_erreur(exc)  # erreurs connues d'Ollama, de Gemini et de Claude
        if message is None:
            raise
        suivi.erreur(message)
        return 1

    meta = {
        "port": config.PORT,
        "genere_le": horodatage.strftime("%Y-%m-%d %H:%M"),
        "jours": args.jours,
        "min_sources": config.MIN_SOURCES,
        "nb_articles": len(articles),
        "nb_medias": len({a.domaine for a in articles if a.domaine not in config.AGREGATEURS}),
        "langues": dict(Counter(referentiel.langue(a.titre) for a in articles)),
        "modele": config.modele_actif(),
        "fournisseur": config.FOURNISSEUR,
        "mode": args.mode,
        "avertissements": list(analyse.AVERTISSEMENTS),
    }
    sauver_faits(dossier, evenements)
    if rapide:
        rapide.garder_empreintes(dossier / "empreintes.npz", [t for ev in evenements for t in (ev["titre"], ev.get("titre_original") or ev["titre"], *(par_id[i].titre for i in ev["articles"][:6]))])
    memoire.retenir(evenements, par_id, horodatage.date(), dossier.name)
    rapport.ecrire(dossier, meta, scores, evenements, synthese, articles, RACINE, trafic)
    suivi.terminer(f"Niveau {scores['niveau'].upper()}, score {scores['global']}/100")
    print(f"\nRapport : {dossier / 'rapport.html'}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=f"État de situation — {config.PORT}")
    p.add_argument("--jours", type=int, default=config.JOURS, help="fenêtre de collecte en jours")
    p.add_argument("--min-sources", type=int, default=config.MIN_SOURCES, help="sources pour confirmer un fait")
    p.add_argument("--collecte-seule", action="store_true", help="ne pas appeler le LLM")
    p.add_argument("--sans-relance", action="store_true", help="pas de recherche ciblée sous le seuil")
    p.add_argument("--sans-gdelt", action="store_true", help="ignorer GDELT (plus rapide)")
    p.add_argument("--fournisseur", choices=["local", "gemini", "claude"], default=config.FOURNISSEUR,
                   help="LLM utilisé : local (Ollama, sans clé), gemini (offre gratuite) ou claude")
    p.add_argument("--modele", default="", help="mode local : modèle Ollama à utiliser à la place de celui du profil")
    p.add_argument("--mode", choices=["rapide", "approfondi"], default=config.MODE_LOCAL,
                   help="mode local : rapide (quelques minutes) ou approfondi (le modèle lit tout, plus de 30 min)")
    p.add_argument("--sortie", help="dossier de l'exécution (par défaut rapports/AAAA-MM-JJ_HHMMSS)")
    args = p.parse_args()
    config.MIN_SOURCES = args.min_sources
    config.GDELT_ACTIF = not args.sans_gdelt
    config.FOURNISSEUR = args.fournisseur
    config.MODELE_LOCAL = args.modele or config.MODELE_LOCAL
    config.appliquer_fournisseur()
    if args.fournisseur != "local":
        args.mode = "approfondi"
    elif args.mode == "rapide":
        config.MAX_RELANCES = config.RAPIDE_MAX_RELANCES

    horodatage = datetime.now(timezone.utc)
    dossier = Path(args.sortie) if args.sortie else RACINE / horodatage.strftime("%Y-%m-%d_%H%M%S")
    dossier.mkdir(parents=True, exist_ok=True)
    options = {"jours": args.jours, "min_sources": args.min_sources, "collecte_seule": args.collecte_seule,
               "sans_relance": args.sans_relance, "sans_gdelt": args.sans_gdelt,
               "fournisseur": args.fournisseur, "mode": args.mode, "modele": config.modele_actif()}
    suivi = Progression(dossier, options)
    try:
        return executer(args, dossier, horodatage, suivi)
    except Exception as exc:  # toute autre panne est consignée pour l'interface
        traceback.print_exc()
        suivi.erreur(f"{type(exc).__name__} : {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
