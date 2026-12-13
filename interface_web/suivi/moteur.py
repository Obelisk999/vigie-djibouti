"""Ce que le site demande au moteur de l'agent : recalculer un score, retrouver un fait, relever les capteurs, écrire un bulletin."""

from __future__ import annotations

import json
import sys
import threading
from datetime import date, datetime, timezone

from django.conf import settings

from . import executions as ex

if str(settings.AGENT_DIR) not in sys.path:
    sys.path.append(str(settings.AGENT_DIR))

_verrou = threading.Lock()   # une seule question à la fois : le PC n'a pas de carte graphique


# --- Capteurs ---------------------------------------------------------------------------

def capteurs() -> dict:
    import capteurs as module
    return module.relever()


# --- Validation humaine --------------------------------------------------------------------

CONTROLE = [
    ("sources", "J'ai ouvert au moins une source de chaque fait grave."),
    ("officiel", "J'ai comparé avec les avis officiels du jour (UKMTO, JMIC)."),
    ("trafic", "Les navires comptés par PortWatch ne contredisent pas le niveau."),
    ("doublons", "Aucun fait n'est compté deux fois."),
    ("date", "Aucun fait ancien n'est présenté comme nouveau."),
    ("mesures", "Les mesures proposées conviennent au port."),
]


def validation(ident: str) -> dict:
    return ex.lire_validation(ident)


def _ecrire(ident: str, v: dict) -> None:
    (ex.dossier(ident) / "validation.json").write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")


def recalculer(ident: str, decisions: dict) -> dict:
    """Le score sans les faits écartés par l'humain."""
    import score
    d = ex.dossier(ident)
    lire = ex._lire_json
    faits = [dict(ev) for n, ev in enumerate(ex.evenements(d), 1) if decisions.get(str(n)) != "refuse"]
    trafic, releve = lire(d / "portwatch.json", {}) or {}, lire(d / "capteurs.json", {}) or {}
    souvenirs = lire(d / "souvenirs.json", []) or []
    return score.calculer(faits + souvenirs, {"lieux": trafic.get("lieux", []) + releve.get("alertes", [])}, date.fromisoformat(ident[:10]))


def decider(ident: str, numero: int, decision: str) -> dict:
    """Accepter, écarter, ou effacer la décision sur un fait. Un fait écarté est aussi oublié par la mémoire de l'agent."""
    import memoire
    faits = ex.evenements(ex.dossier(ident))
    if not 1 <= numero <= len(faits):
        raise ValueError("fait inconnu")
    v = validation(ident)
    if v.get("signature"):
        raise ValueError("analyse déjà signée")
    if v.get("visa"):
        raise ValueError("un premier visa est posé : rouvrez l'analyse pour changer les faits")
    avant = v["decisions"].get(str(numero))
    if decision in ("accepte", "refuse"):
        v["decisions"][str(numero)] = decision
    else:
        v["decisions"].pop(str(numero), None)
    maintenant = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    v["journal"].append({"le": maintenant, "fait": faits[numero - 1]["titre"][:110], "decision": decision or "effacée"})
    v["scores"] = recalculer(ident, v["decisions"])
    _ecrire(ident, v)
    from collecte import Article
    par_id = {a["id"]: Article(**a) for a in ex._lire_json(ex.dossier(ident) / "articles.json", [])}
    if decision == "refuse":
        memoire.refuser(faits[numero - 1], par_id, "validation", "écarté dans la salle de validation", maintenant)
    elif avant == "refuse":
        memoire.accepter(faits[numero - 1], par_id)
    return v


def signer(ident: str, nom: str, fonction: str, coches: list[str], remarque: str, identifiant: str = "", double: bool = False) -> dict:
    """Signe l'analyse. Niveau rouge (double=True) : la première signature n'est qu'un visa, la seconde, d'un autre validateur, valide."""
    v = validation(ident)
    v["scores"] = recalculer(ident, v["decisions"])
    tampon = {"nom": nom[:60], "fonction": fonction[:60], "remarque": remarque[:400], "coches": coches,
              "le": datetime.now(timezone.utc).strftime("%d/%m/%Y à %H:%M UTC"), "identifiant": identifiant}
    if double and not v.get("visa"):
        v["visa"] = tampon
    else:
        if v.get("visa"):
            tampon["visa"] = v.pop("visa")
        v["signature"] = tampon
    _ecrire(ident, v)
    return v


def rouvrir(ident: str) -> None:
    v = validation(ident)
    v.pop("signature", None)
    v.pop("visa", None)
    _ecrire(ident, v)


# --- Demander à la Vigie ---------------------------------------------------------------------

PROCHE = 0.47      # en dessous, le fait ne répond pas à la question


def repondre(ident: str, question: str) -> dict:
    """Retrouve les faits et les articles qui parlent de la question. Le modèle ne rédige rien : il ne peut donc rien inventer."""
    import numpy as np
    import rapide
    d = ex.dossier(ident)
    faits = ex.evenements(d)
    articles = {a["id"]: a for a in ex._lire_json(d / "articles.json", [])}
    textes = [(k, t) for k, ev in enumerate(faits)
              for t in dict.fromkeys([ev["titre_brut"], ev.get("titre_original") or ev["titre_brut"], *(articles[i]["titre"] for i in ev["articles"][:6] if i in articles)])]
    with _verrou:
        rapide._lexical = False
        rapide.reprendre_empreintes(d / "empreintes.npz")
        rapide._preparer([question, *(t for _, t in textes)])
        if rapide._lexical:
            return {"erreur": "Le modèle de comparaison ne répond pas. Ouvrez l'application Ollama, puis réessayez."}
        q = np.array(rapide._vecteurs[question])
        notes: dict[int, float] = {}
        for k, t in textes:
            notes[k] = max(notes.get(k, 0.0), float(q @ np.array(rapide._vecteurs[t])))
    meilleurs = [(k, n) for k, n in sorted(notes.items(), key=lambda kv: -kv[1])[:4] if n >= max(PROCHE, max(notes.values()) - 0.10)]
    return {"faits": [{"numero": k + 1, "titre": faits[k]["titre"], "statut": faits[k].get("statut"), "effet": faits[k]["effet"],
                       "medias": faits[k].get("nb_sources", 0), "sources": faits[k].get("sources", [])[:5], "date": (faits[k].get("vu_le") or faits[k]["date"])[:10],
                       "proche": round(100 * n)} for k, n in meilleurs]}


# --- Bulletin en quatre langues ------------------------------------------------------------------

_MOIS = {"fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
         "en": "January February March April May June July August September October November December".split(),
         "ar": "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split(),
         "so": "Janaayo Febraayo Maarso Abriil Maajo Juun Luulyo Agoosto Sebtembar Oktoobar Nofembar Disembar".split()}
_NIVEAU = {"fr": {"vert": "vert", "orange": "orange", "rouge": "rouge"}, "en": {"vert": "green", "orange": "orange", "rouge": "red"},
           "ar": {"vert": "أخضر", "orange": "برتقالي", "rouge": "أحمر"}, "so": {"vert": "cagaar", "orange": "oranji", "rouge": "casaan"}}
_MER = {"vert": "mer calme", "orange": "mer agitée", "rouge": "tempête"}


def bulletin(ident: str, min_sources: int) -> list[dict]:
    """Le même bulletin en français, anglais, arabe et somali. Les phrases sont écrites d'avance : seuls les chiffres changent."""
    d = ex.dossier(ident)
    s = ex.scores(ident)
    if not s:
        return []
    faits = ex.evenements(d)
    n, c = len(faits), sum(ev.get("statut") == "confirme" for ev in faits)
    lieux = {x["cle"]: x for x in (ex._lire_json(d / "portwatch.json", {}) or {}).get("lieux", [])}
    meteo = (ex._lire_json(d / "capteurs.json", {}) or {}).get("meteo")
    a, m, j = map(int, ident[:10].split("-"))
    le = {lg: f"{j} {_MOIS[lg][m - 1]} {a}" for lg in _MOIS}
    note = f"{s['global']:.0f}"
    fr = [f"Ici la Vigie Djibouti, bulletin du {le['fr']}.", f"{_MER[s['niveau']].capitalize()} : niveau {_NIVEAU['fr'][s['niveau']]}, {note} sur 100.",
          f"L'agent a relevé {n} faits. {c} {'sont confirmés' if c > 1 else 'est confirmé'} par au moins {min_sources} médias indépendants."]
    forts = sorted((ev for ev in faits if ev["effet"] == "risque" and ev.get("statut") != "non_confirme"), key=lambda ev: -(ev.get("poids") or 0))[:2]
    fr += [f"À retenir : {ev['titre'].rstrip('.')}." for ev in forts if ev.get("titre")]
    en = [f"This is Vigie Djibouti, bulletin of {le['en']}.", f"Alert level: {_NIVEAU['en'][s['niveau']]}, {note} out of 100.",
          f"The agent found {n} facts. {c} {'are' if c != 1 else 'is'} confirmed by at least {min_sources} independent media."]
    ar = [f"هنا فيجي جيبوتي، نشرة {le['ar']}.", f"مستوى الخطر: {_NIVEAU['ar'][s['niveau']]}، {note} من 100.",
          f"رصد الوكيل {n} حدثًا، منها {c} أكدتها {min_sources} وسائل إعلام مستقلة على الأقل."]
    so = [f"Waa Vigie Djibouti, warbixinta {le['so']}.", f"Heerka halista: {_NIVEAU['so'][s['niveau']]}, {note} / 100.",
          f"Waxaa la helay {n} dhacdo, {c} ka mid ahna waxaa xaqiijiyay ugu yaraan {min_sources} warbaahin oo madaxbannaan."]
    if {"bab", "djibouti"} <= set(lieux):
        x, y = f"{lieux['bab']['recent']:.0f}", f"{lieux['djibouti']['recent']:.0f}"
        fr.append(f"{x} navires passent chaque jour à Bab el-Mandeb, {y} accostent à Djibouti.")
        en.append(f"{x} ships cross Bab el-Mandeb each day, {y} call at the port of Djibouti.")
        ar.append(f"تعبر مضيق باب المندب {x} سفينة يوميًا، وترسو {y} سفن يوميًا في ميناء جيبوتي.")
        so.append(f"Maalin kasta {x} markab ayaa mara Baab al-Mandab, {y} markabna waxay ku soo xidhaan dekedda Jabuuti.")
    if meteo:
        t, w = meteo["temperature"], meteo["vent"]
        fr.append(f"Au port : {t} degrés, vent de {w} nœuds.")
        en.append(f"At the port: {t} degrees, wind {w} knots.")
        ar.append(f"الطقس في الميناء: {t} درجة مئوية، وسرعة الرياح {w} عقدة.")
        so.append(f"Cimilada dekedda: {t} darajo, dabayshuna waa {w} knot.")
    fr.append("Bulletin automatique, à valider par un responsable.")
    en.append("Automatic bulletin, to be checked by an officer.")
    ar.append("أُعدّت هذه النشرة آليًا، ويجب أن يراجعها مسؤول قبل نشرها.")
    so.append("Warbixintan waxaa sameeyay barnaamij; waa in mas'uul hubiyaa.")
    return [{"code": "fr", "voix": "fr-FR", "nom": "Français", "sens": "ltr", "phrases": fr}, {"code": "en", "voix": "en-US", "nom": "English", "sens": "ltr", "phrases": en},
            {"code": "ar", "voix": "ar-SA", "nom": "العربية", "sens": "rtl", "phrases": ar}, {"code": "so", "voix": "so-SO", "nom": "Soomaali", "sens": "ltr", "phrases": so}]


# --- Ce qui a changé, et les preuves ----------------------------------------------------------------

def changements(ident: str, precedente: str) -> dict:
    """Ce que la dernière analyse apporte : les faits dont aucun article n'avait été vu, et l'écart de score."""
    vus = {(a["domaine"], a["titre"]) for a in ex._lire_json(ex.dossier(precedente) / "articles.json", [])}
    articles = {a["id"]: a for a in ex._lire_json(ex.dossier(ident) / "articles.json", [])}
    neufs = [{**ev, "numero": n} for n, ev in enumerate(ex.evenements(ex.dossier(ident)), 1)
             if not any((articles[i]["domaine"], articles[i]["titre"]) in vus for i in ev["articles"] if i in articles)]
    neufs.sort(key=lambda ev: (ev.get("poids") or 0, ev.get("nb_sources", 0)), reverse=True)
    s, p = ex.scores(ident), ex.scores(precedente)
    comparable = s.get("formule") == p.get("formule")      # deux formules de score différentes ne se soustraient pas
    return {"neufs": neufs[:4], "nb": len(neufs), "ecart": round(s["global"] - p["global"], 1) if comparable else None, "depuis": ex.date_affichee(precedente)}


def preuves() -> dict:
    dossier = settings.AGENT_DIR / "rejeu"
    lire = ex._lire_json
    return {"rejeu": lire(dossier / "resultats.json"), "avant": lire(dossier / "robustesse_avant.json"), "apres": lire(dossier / "robustesse.json"),
            "mesures": lire(settings.AGENT_DIR / "modeles" / "mesures.json")}
