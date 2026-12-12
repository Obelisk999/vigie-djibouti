"""Rapport de situation : Markdown, page HTML (tableau de bord), JSON et historique CSV."""

from __future__ import annotations

import csv
import json
import time
from html import escape
from pathlib import Path

import config
from collecte import Article

STATUTS = {
    "confirme": "Confirmé",
    "partiel": "Partiel",
    "contradictoire": "Contradictoire",
    "non_confirme": "Non confirmé",
}
COULEURS = {"vert": "#0a7d4c", "orange": "#c2500a", "rouge": "#c8351b"}


def _liens_sources(ev: dict, par_id: dict[int, Article]) -> list[tuple[str, str]]:
    """Un lien par média indépendant : (domaine, url du premier article de ce média)."""
    liens = {}
    for i in ev["articles"]:
        a = par_id.get(i)
        if a and a.domaine in ev["sources"] and a.domaine not in liens:
            liens[a.domaine] = a.url
    return list(liens.items())


def _trier(evenements: list[dict]) -> tuple[list, list, list]:
    risques = [e for e in evenements if e["effet"] == "risque" and e["statut"] != "non_confirme"]
    opportunites = [e for e in evenements if e["effet"] == "opportunite" and e["statut"] != "non_confirme"]
    faibles = [e for e in evenements if e["statut"] == "non_confirme"]
    risques.sort(key=lambda e: (e.get("poids", 0), e["gravite"]), reverse=True)
    return risques, opportunites, faibles


# --- Markdown -----------------------------------------------------------------

def markdown(meta: dict, scores: dict, evenements: list[dict], synthese: dict, par_id: dict, trafic: dict | None = None) -> str:
    risques, opportunites, faibles = _trier(evenements)
    L = [
        f"# État de situation — {config.PORT}",
        "",
        f"Généré le {meta['genere_le']} (UTC) · fenêtre de {meta['jours']} jours · "
        f"{meta['nb_articles']} articles de {meta['nb_medias']} médias",
        "",
        f"**Niveau global : {scores['niveau'].upper()} — score {scores['global']}/100**",
        "",
        *[f"> Analyse incomplète. {a}\n" for a in meta.get("avertissements", [])],
        "## Synthèse",
        "",
        synthese["synthese"],
        "",
        "### Points de vigilance",
        "",
        *[f"- {v}" for v in synthese["vigilance"]],
        "",
        "### Recommandations",
        "",
        *[f"- {r}" for r in synthese["recommandations"]],
        "",
        "## Scores par catégorie",
        "",
        "| Catégorie | Poids | Score /100 | Niveau |",
        "| --- | --- | --- | --- |",
        *[
            f"| {c['libelle']} | {c['poids']:.2f} | {c['score']} | {c['niveau']} |"
            for c in sorted(scores["categories"].values(), key=lambda c: c["score"], reverse=True)
        ],
        "",
    ]

    if (trafic or {}).get("lieux"):
        L.extend([
            "## Trafic des navires (IMF PortWatch)", "",
            "| Lieu | Navires par jour | Le mois d'avant | Avant la crise (2023) | Mesuré jusqu'au |", "| --- | --- | --- | --- | --- |",
            *[f"| {x['nom']} | {x['recent_txt']} | {x['mois_txt']} | {x['avant_txt']} | {x['fin_txt']} |" for x in trafic["lieux"]], "",
        ])

    def bloc(titre: str, liste: list[dict]) -> None:
        L.extend([f"## {titre}", ""])
        if not liste:
            L.extend(["Aucun.", ""])
            return
        for ev in liste:
            L.append(
                f"### {ev['titre']}\n\n{ev['date']} · {config.CATEGORIES[ev['categorie']][0]} · "
                f"gravité {ev['gravite']}/5 · **{STATUTS[ev['statut']]} ({ev['nb_sources']} sources)**\n\n{ev['resume']}"
                + (f"\n\nPortWatch : {ev['trafic']['texte']}" if ev.get("trafic") else "")
            )
            if ev.get("contradiction"):
                L.append(f"\n> Désaccord entre sources : {ev['contradiction']}")
            sources = ", ".join(f"[{d}]({u})" for d, u in _liens_sources(ev, par_id))
            L.extend([f"\nSources : {sources}", ""])

    bloc("Événements à risque", risques)
    bloc("Opportunités", opportunites)
    bloc("Signaux faibles (moins de 3 sources)", faibles)
    L.extend([
        "## Méthode",
        "",
        f"Un fait est confirmé à partir de {config.MIN_SOURCES} médias indépendants (domaines distincts, "
        "agrégateurs et reprises mot pour mot exclus). Sous ce seuil, l'agent relance une recherche ciblée. "
        "Score d'un événement = gravité/5 × confirmation × proximité × 0,5^(âge/7 j) ; "
        "catégorie = 100 × (1 − ∏(1 − s)) ; global = moyenne pondérée des catégories.",
        "",
    ])
    return "\n".join(L)


# --- HTML (tableau de bord) ------------------------------------------------------

def html_page(meta: dict, scores: dict, evenements: list[dict], synthese: dict, par_id: dict, trafic: dict | None = None) -> str:
    risques, opportunites, faibles = _trier(evenements)
    e = escape

    def barre(c: dict) -> str:
        return (
            f"<tr><td>{e(c['libelle'])}</td><td class='n'>{c['poids']:.2f}</td>"
            f"<td><div class='barre'><span style='width:{c['score']}%;background:{COULEURS[c['niveau']]}'></span></div></td>"
            f"<td class='n'>{c['score']}</td></tr>"
        )

    def carte(ev: dict) -> str:
        sources = " · ".join(f"<a href='{e(u)}' target='_blank' rel='noopener'>{e(d)}</a>" for d, u in _liens_sources(ev, par_id))
        mesure = f"<p><b>PortWatch :</b> {e(ev['trafic']['texte'])}</p>" if ev.get("trafic") else ""
        desaccord = f"<p class='desaccord'>Désaccord : {e(ev['contradiction'])}</p>" if ev.get("contradiction") else ""
        return (
            f"<article><h3>{e(ev['titre'])}</h3>"
            f"<p class='meta'>{e(ev['date'])} · {e(config.CATEGORIES[ev['categorie']][0])} · gravité {ev['gravite']}/5 · "
            f"<span class='statut {ev['statut']}'>{STATUTS[ev['statut']]} — {ev['nb_sources']} sources</span></p>"
            f"<p>{e(ev['resume'])}</p>{desaccord}{mesure}<p class='sources'>Sources : {sources}</p></article>"
        )

    def section(titre: str, liste: list[dict]) -> str:
        corps = "".join(carte(ev) for ev in liste) or "<p>Aucun.</p>"
        return f"<h2>{e(titre)}</h2>{corps}"

    navires = ""
    if (trafic or {}).get("lieux"):
        lignes = "".join(f"<tr><td>{e(x['nom'])}</td><td class='n'>{x['recent_txt']}</td><td class='n'>{x['mois_txt']}</td>"
                         f"<td class='n'>{x['avant_txt']}</td><td class='n'>{x['fin_txt']}</td></tr>" for x in trafic["lieux"])
        navires = ("<h2>Trafic des navires (<a href='https://portwatch.imf.org'>IMF PortWatch</a>)</h2><table><tr><td></td>"
                   "<td class='n'>Par jour</td><td class='n'>Le mois d'avant</td><td class='n'>En 2023</td>"
                   f"<td class='n'>Jusqu'au</td></tr>{lignes}</table>")

    cats = sorted(scores["categories"].values(), key=lambda c: c["score"], reverse=True)
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>État de situation — {e(config.PORT)} — {e(meta['genere_le'])}</title>
<style>
body{{font:16px/1.55 "Segoe UI",system-ui,sans-serif;max-width:900px;margin:0 auto;padding:2rem 1.2rem;color:#06262e;background:#f4f9f7}}
h1{{margin:0 0 .2rem;font-size:2.2rem;line-height:1.1}} h2{{margin:2.2rem 0 .6rem;border-bottom:3px solid #06262e;padding-bottom:.3rem}} a{{color:#056a70}}
.meta,.sources{{color:#44636a;font-size:14px}} .alerte{{background:#fff3cf;padding:.7rem 1rem;border-radius:10px}}
.niveau{{display:inline-block;padding:.4rem .9rem;border-radius:6px;color:#fff;font-weight:600;
background:{COULEURS[scores['niveau']]}}}
table{{border-collapse:collapse;width:100%}} td{{padding:.35rem .5rem;border-bottom:1px solid #eee}}
.n{{text-align:right;width:4rem}} .barre{{background:#eee;height:10px;border-radius:5px}}
.barre span{{display:block;height:10px;border-radius:5px}}
article{{background:#fff;border-radius:12px;padding:.4rem 1.2rem;margin:.8rem 0;box-shadow:0 1px 0 rgba(6,38,46,.14)}}
.statut{{padding:0 .4rem;border-radius:4px;font-weight:600}} .confirme{{background:#e8f5e9;color:#2e7d32}}
.partiel{{background:#fff3e0;color:#ef6c00}} .contradictoire{{background:#fce4ec;color:#ad1457}}
.non_confirme{{background:#eceff1;color:#546e7a}} .desaccord{{color:#ad1457}}
</style></head><body>
<h1>État de situation — {e(config.PORT)}</h1>
<p class="meta">Généré le {e(meta['genere_le'])} (UTC) · fenêtre de {meta['jours']} jours ·
{meta['nb_articles']} articles de {meta['nb_medias']} médias · règle des {config.MIN_SOURCES} sources</p>
<p><span class="niveau">Niveau {e(scores['niveau'].upper())} — {scores['global']}/100</span></p>
{''.join(f"<p class='alerte'>Analyse incomplète. {e(a)}</p>" for a in meta.get('avertissements', []))}
<h2>Synthèse</h2><p>{e(synthese['synthese'])}</p>
<h3>Points de vigilance</h3><ul>{''.join(f'<li>{e(v)}</li>' for v in synthese['vigilance'])}</ul>
<h3>Recommandations</h3><ul>{''.join(f'<li>{e(r)}</li>' for r in synthese['recommandations'])}</ul>
<h2>Scores par catégorie</h2><table>{''.join(barre(c) for c in cats)}</table>
{navires}
{section('Événements à risque', risques)}
{section('Opportunités', opportunites)}
{section('Signaux faibles (moins de 3 sources)', faibles)}
</body></html>"""


# --- Écriture ---------------------------------------------------------------

def ecrire_json(chemin: Path, donnees) -> None:
    """Écrit puis renomme, pour que l'interface ne lise jamais un fichier à moitié écrit."""
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    for essai in range(20):
        try:
            tmp.replace(chemin)
            return
        except PermissionError:  # Windows : l'interface est en train de lire le fichier
            if essai == 19:
                raise
            time.sleep(0.05)


def ecrire(dossier: Path, meta: dict, scores: dict, evenements: list[dict], synthese: dict,
           articles: list[Article], racine: Path, trafic: dict | None = None) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    par_id = {a.id: a for a in articles}
    ecrire_json(dossier / "articles.json", [a.to_dict() for a in articles])
    ecrire_json(dossier / "etat.json",
                {"meta": meta, "scores": scores, "synthese": synthese, "evenements": evenements})
    (dossier / "rapport.md").write_text(markdown(meta, scores, evenements, synthese, par_id, trafic), encoding="utf-8")
    (dossier / "rapport.html").write_text(html_page(meta, scores, evenements, synthese, par_id, trafic), encoding="utf-8")

    historique = racine / "historique.csv"
    nouveau = not historique.exists()
    with historique.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if nouveau:
            w.writerow(["date", "score_global", "niveau", *config.CATEGORIES, "nb_articles", "nb_medias"])
        w.writerow([meta["genere_le"], scores["global"], scores["niveau"],
                    *[scores["categories"][c]["score"] for c in config.CATEGORIES],
                    meta["nb_articles"], meta["nb_medias"]])
