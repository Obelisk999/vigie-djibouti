"""Le Regroupeur : deux titres racontent-ils le même fait ?

C'est un petit modèle que nous avons entraîné (régression logistique) sur des paires de titres annotées. Pour chaque
paire il regarde une quinzaine d'indices simples (ressemblance des empreintes, lieux, acteurs et actions en commun, dates...)
et répond une probabilité entre 0 et 1. L'entraînement est dans livrables/3_Modeles ; les poids dans modeles/regroupeur.json.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np

import referentiel

FICHIER = Path(__file__).resolve().parent / "modeles" / "regroupeur.json"

# --- Ce que l'on repère dans un titre, dans les quatre langues --------------------------------

LIEUX = {
    "bab": r"mande?b|mandab|المندب", "mer_rouge": r"red sea|mer rouge|البحر الاحمر|badda cas", "aden_golfe": r"gulf of aden|golfe d'aden|خليج عدن|gacanka",
    "aden_ville": r"(?<!gulf of )(?<!golfe d')\baden\b(?! gulf)", "djibouti": r"djibouti|jabuuti|جيبوتي", "doraleh": r"doraleh|dorale", "damerjog": r"damerjog",
    "suez": r"suez|السويس", "hodeida": r"hod?d?ei?da|hudayda|الحديدة", "mocha": r"mo[ck]h?a\b|mokha", "djeddah": r"jeddah|djeddah|djedda|جدة", "jazan": r"jazan|jizan|gizan|جازان",
    "farasan": r"farasan|فرسان", "riyad": r"riyadh|riyad\b|الرياض", "ras_isa": r"ras iss?a", "ormuz": r"hormuz|ormuz|هرمز", "berbera": r"berbera|somaliland", "oman": r"\boman\b",
    "caspienne": r"caspi", "eilat": r"eilat", "gaza": r"\bgaza\b", "assab": r"\bassab\b", "perim": r"perim|mayy?un", "ain_sokhna": r"sokhna", "socotra": r"socotra|soqotra",
}
ACTEURS = {
    "houthis": r"houthi|ansarallah|حوثي|xuuti", "arabie": r"saudi|saoudi|riyad|coalition|السعودي", "emirats": r"\buae\b|emirat|emirati", "iran": r"\biran", "israel": r"israel", "usa": r"\bus\b|\bu\.s\.|united states|etats-unis|american|americain|pentagon|washington|trump",
    "france": r"\bfrench\b|\bfrance\b|francais", "inde": r"\bindia|\binde\b|\bindien", "philippines": r"filipino|philippin", "madagascar": r"madagascar|malgache|randrianirina", "chine": r"\bchin[ae]|chinois",
    "ue": r"\beu\b|\bue\b|european|eunavfor|aspides|union europeenne", "egypte": r"egypt", "somalie": r"somali(a|e)?\b|soomaal|صومال", "erythree": r"eritrea|erythree|اريتري", "ethiopie": r"ethiop|itoobiy|اثيوبي", "coree": r"korea|coree",
    "pakistan": r"pakistan", "allemagne": r"german|allemand|hapag", "grande_bretagne": r"\buk\b|british|britain|britannique|royal navy|royaume-uni|ukmto|hms", "maersk": r"maersk", "cma": r"cma cgm", "msc": r"\bmsc\b", "bp": r"\bbp\b",
    "dangote": r"dangote", "pirates": r"pirat|pirac|burcad|قراصن", "onu": r"\bun\b|\bonu\b|united nations|guterres|nations unies", "galaxy": r"galaxy leader", "marsa_virgo": r"marsa virgo", "carney": r"\bcarney\b", "merve": r"manta|merve", "japon": r"japan|japon", "norvege": r"norw|norveg|strinda",
}
ACTIONS = {
    "prise": r"seiz|captur|took control|take[sn]? (full )?control|gain\w* control|regain|recaptur|retreat|withdr|pull(s|ed)? back|fall back|s'empar|pris le controle|prennent le controle|reprennent|retir|retrait|grip|سيطر|استول|qabsa",
    "detournement": r"hijack|detourn|board(s|ed)?\b|aborde|\bseize[sd]? .{0,25}(ship|vessel|tanker)|afduub|خطف|اختطاف",
    "frappe": r"strike|struck|attack|attaqu|missile|drone|frapp|\bhit\b|bomb|targeted|cible|fires|explo|قصف|هجوم|صاروخ|weerar|gantaal",
    "menace": r"threat|menac|warn|vow|تهديد|تحذ|hanjab", "riposte": r"repel|repouss|thwart|foil|dejou|intercept|shoot(s)? down|shot down|downed|abat|احباط",
    "accord": r"agreement|accord|sign(s|ed|ent|ature)?\b|partner|partenariat|اتفاق|heshiis", "argent": r"\bmillion|milliard|billion|financ|fund|invest|€|\$|تمويل|استثمار|maalgash",
    "extension": r"expan|extension|agrandi|muscle|توسع|ballaar", "trafic": r"traffic|trafic|transit|rebound|plunge|port calls|reprise|reroute|divert|suspend|pause|avoid|evite|deroute|contourn", "refus": r"refus|turn down|reject",
    "sauvetage": r"rescu|repatri|secour|sauv|missing|sink|sank|sunk|coul", "visite": r"visit|recu avec|honneur|sur les quais", "liberation": r"releas|freed|libere|abandon|leave|left|quitte|vacate|abort", "patrouille": r"patrol|patrouille|task force|coalition navale|guardian|escort|deploy|deploi|navy|naval",
    "documentaire": r"documentar|last year|l'an dernier", "marche": r"price|prix|cost|cout|insur|assur|rate|receipts|recettes|market|bourse|oil|petrole", "analyse": r"why|pourquoi|how |comment |explain|analys|what |insight|\?",
}


def _motifs(dico: dict) -> dict:
    return {k: re.compile(v) for k, v in dico.items()}


_LIEUX, _ACTEURS, _ACTIONS = map(_motifs, (LIEUX, ACTEURS, ACTIONS))
_VIDES = set("""dans pour avec sans leur leurs cette plus mais entre vers sous apres avant selon contre from with that this les des une sur aux est par
qui que the and for its are has how who why via new says into over after amid will have been their about near what when were than they""".split())


def lire(titre: str, jour: str) -> dict:
    """Tout ce que le Regroupeur retient d'un titre."""
    t = referentiel.simple(titre)
    mots = {m[:6] for m in re.findall(r"[^\W\d_]{3,}", t) if m not in _VIDES}
    return {
        "lieux": {k for k, m in _LIEUX.items() if m.search(t)}, "acteurs": {k for k, m in _ACTEURS.items() if m.search(t)},
        "actions": {k for k, m in _ACTIONS.items() if m.search(t)}, "nombres": set(re.findall(r"\d+", t)), "mots": mots,
        "categorie": referentiel.categorie(titre), "gravite": referentiel.gravite_titre(titre), "langue": referentiel.langue(titre),
        "jour": date.fromisoformat(jour[:10]),
    }


def _commun(a: set, b: set) -> tuple[float, float]:
    """(part commune, 1 si les deux en parlent sans rien avoir en commun)."""
    if not a or not b:
        return 0.0, 0.0
    c = len(a & b) / len(a | b)
    return c, float(not a & b)


INDICES = ["ressemblance", "ressemblance brute", "mots rares communs", "même langue", "lieux communs", "lieux différents", "acteurs communs", "acteurs différents",
           "actions communes", "actions différentes", "même sujet", "écart de gravité", "jours d'écart", "nombres communs", "ressemblance forte", "ressemblance × lieux", "ressemblance × actions"]


def rarete(fiches: list[dict]) -> dict:
    """Poids de chaque mot : un mot présent dans tous les titres n'apprend rien."""
    n = len(fiches)
    return {m: math.log((1 + n) / (1 + k)) for m, k in Counter(m for f in fiches for m in f["mots"]).items()}


def indices(a: dict, b: dict, cos_c: float, cos_b: float, poids: dict) -> list[float]:
    """La liste de nombres que le modèle reçoit pour une paire de titres."""
    somme = lambda mots: sum(poids.get(m, 1.0) for m in mots)
    total = somme(a["mots"] | b["mots"])
    rares = somme(a["mots"] & b["mots"]) / total if total else 0.0
    (lc, ld), (ac, ad), (oc, od) = (_commun(a[k], b[k]) for k in ("lieux", "acteurs", "actions"))
    return [cos_c, cos_b, rares, float(a["langue"] == b["langue"]), lc, ld, ac, ad, oc, od, float(a["categorie"] == b["categorie"]),
            abs(a["gravite"] - b["gravite"]) / 4, abs((a["jour"] - b["jour"]).days) / 4, _commun(a["nombres"], b["nombres"])[0],
            max(0.0, cos_c - 0.5), cos_c * lc, cos_c * oc]


class Regroupeur:
    def __init__(self, chemin: Path = FICHIER):
        m = json.loads(chemin.read_text(encoding="utf-8"))
        if m["indices"] != INDICES:
            raise ValueError("le modèle ne correspond pas à ce programme : il faut le réentraîner")
        self.moyenne, self.echelle = np.array(m["moyenne"]), np.array(m["echelle"])
        self.poids, self.biais, self.seuil = np.array(m["poids"]), m["biais"], m["seuil"]
        # L'empreinte moyenne de chaque langue, mesurée une fois sur des centaines de titres. La calculer sur les seuls titres du
        # jour effacerait le fait du jour : en pleine crise, la moyenne du jour EST la crise.
        self.centres = {lg: np.array(v) for lg, v in m["centres"].items()}

    def probabilites(self, X: list[list[float]]) -> np.ndarray:
        z = (np.array(X) - self.moyenne) / self.echelle @ self.poids + self.biais
        return 1 / (1 + np.exp(-z))


def charger() -> Regroupeur | None:
    try:
        return Regroupeur()
    except (FileNotFoundError, KeyError, ValueError):
        return None


def grouper(sim: np.ndarray, seuil: float) -> list[list[int]]:
    """Réunit les deux groupes les plus proches, en moyenne, tant que leur probabilité dépasse le seuil."""
    n = len(sim)
    groupes = [[i] for i in range(n)]
    if n < 2:
        return groupes
    S = sim.astype(float).copy()
    np.fill_diagonal(S, -1)
    taille, vivant = np.ones(n), np.ones(n, bool)
    while True:
        k = int(S.argmax())
        x, y = divmod(k, n)
        if S[x, y] < seuil:
            break
        # lien moyen : la ressemblance du nouveau groupe est la moyenne pondérée des deux anciens
        ligne = (taille[x] * S[x] + taille[y] * S[y]) / (taille[x] + taille[y])
        ligne[~vivant] = -1
        S[x], S[:, x] = ligne, ligne
        S[x, x] = -1
        S[y], S[:, y] = -1, -1
        groupes[x] += groupes[y]
        taille[x] += taille[y]
        vivant[y] = False
    return [g for i, g in enumerate(groupes) if vivant[i]]
