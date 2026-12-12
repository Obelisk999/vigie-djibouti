"""Grille métier : range un titre de presse (français ou anglais) et propose des mesures au port.

Aucun modèle ici : des règles lisibles, que l'on peut montrer et corriger. Le mode rapide s'en sert pour
la catégorie, l'effet et la gravité ; l'interface portuaire s'en sert pour les mesures proposées.
Les motifs sont comparés à un texte en minuscules et sans accents (voir `simple`).
"""

from __future__ import annotations

import re
import unicodedata


def simple(texte: str) -> str:
    texte = unicodedata.normalize("NFD", texte.lower().replace("’", "'").replace("‘", "'"))
    return "".join(c for c in texte if unicodedata.category(c) != "Mn")


def _m(*motifs: str) -> re.Pattern:
    return re.compile("|".join(motifs))


_MOTS_SOMALIS = set("""oo ayaa ayay iyo kala kasoo kusoo lagu laga looga loogu uu uga waa waxaa waxay kadib kaddib inuu inay soo sida cusub ugu
ee ah kale jabuuti soomaaliya soomaali xuutiyiinta badda burcad badeed dekedda markab markabka maraakiibta itoobiya yemen""".split())


def langue(titre: str) -> str:
    """Langue d'un titre : fr, en, ar ou so. Quelques mots courants suffisent, sans modèle."""
    if len(re.findall(r"[\u0600-\u06ff]", titre)) >= 4:
        return "ar"
    t = f" {titre.lower()} "
    mots = re.findall(r"[a-zà-ÿ'’-]+", t)
    so = sum(m in _MOTS_SOMALIS for m in mots) + sum(bool(re.search(r"aa[a-z]*aa|ii[a-z]+ii|[a-z]xuu|uu[a-z]+ii", m)) for m in mots)
    fr = re.findall(r"[éèêàçùœ]|(?<=\s)(?:le|la|les|de|des|du|une|un|et|dans|sur|pour|par|au|aux|en|que|qui|est)(?=\s)|\b[ldn]['’]", t)
    en = re.findall(r"(?<=\s)(?:the|of|and|in|to|as|with|off|on|for|at|from|by|is|are|after|despite)(?=\s)", t)
    if so >= 2 and so > max(len(fr), len(en)):
        return "so"
    return "fr" if len(fr) > len(en) else "en"


# --- Le sujet concerne-t-il le port ? -----------------------------------------------

DETROIT = r"mande?b|mandab"
NAVIRES = r"\bships?\b|shipping|vessel|tanker|bulker|\bcrew|navire|petrolier|cargo|equipage|seafarer|\bmarins\b" \
          r"|سفين|سفن|ناقل|بحار|\bmarkab|\bmaraakii?b|\bdoon(ta|yo)"
DETROIT += r"|باب المندب|مضيق"

_ZONE_DIRECTE = _m(r"djibouti", r"doraleh", r"damerjog", DETROIT, r"red sea", r"mer rouge", r"gulf of aden", r"golfe d'aden",
                   r"جيبوتي", r"باب المندب", r"البحر الاحمر", r"خليج عدن", r"jabuuti", r"badda cas", r"gacanka cad")
_ZONE_LARGE = _m(r"houthi", r"somali", r"yemen", r"suez", r"ethiop", r"erythree", r"eritrea", r"berbera", r"assab",
                  r"حوثي", r"يمن", r"صومال", r"اثيوبي", r"السويس", r"اريتري", r"xuuti", r"yaman\b", r"soomaal", r"itoobiy")
_MARITIME = _m(NAVIRES, r"\bports?\b", r"maritime", r"pirat", r"pirac", r"hijack", r"corridor", r"railway", r"\brail\b",
               r"detroit", r"strait", r"sail(s|ed|ing)?\b", r"sgtd", r"freight", r"\bfret\b", r"conteneur", r"container", r"sea access", r"canal", r"\bnav(y|al)\b",
               r"ميناء", r"موان", r"بحري", r"ملاح", r"قراصن", r"قرصن", r"شحن", r"حاوي", r"السويس",
               r"\bdeke?d", r"burcad", r"badeed", r"xamuul", r"konteenar", r"marinn?o?\b")

# Ordre de priorité : le premier motif trouvé donne la catégorie
_CATEGORIES = [
    ("environnement", _m(r"cyclone", r"\bflood", r"inondation", r"earthquake", r"seisme", r"oil spill", r"maree noire",
                         r"drought", r"secheresse", r"heatwave", r"canicule", r"زلزال", r"اعصار", r"فيضان", r"تسرب نفطي", r"dhulgariir", r"duufaan", r"abaar(ta|aha)")),
    ("piraterie", _m(r"pirat", r"pirac", r"hijack", r"armed guards", r"قراصن", r"قرصن", r"خطف سفين", r"اختطاف", r"burcad", r"afduub")),
    ("operations_portuaires", _m(r"doraleh", r"damerjog", r"port de djibouti", r"port of djibouti", r"djibouti'?s? port",
                                 r"transship", r"transbord", r"sgtd", r"djibouti terminal", r"obock port",
                                 r"ميناء جيبوتي", r"موان\w* جيبوتي", r"دوراليه?", r"deke?d\w* (ee )?(magaalada )?jabuuti", r"jabuuti\w*.{0,25}deke?d")),  # sgtd : l'exploitant du terminal de Doraleh
    ("corridor_ethiopien", _m(r"ethiop.*(corridor|rail|cargo|freight|fret|export|import|\bports?\b|trade|route|sea access|"
                              r"power link|interconnexion|energy|energ|electri)",
                              r"(corridor|railway|rail|interconnexion|power link).*ethiop", r"\bedr\b", r"dry port", r"port sec",
                              r"اثيوبي.*(ميناء|موان|ممر|سكة|منفذ|بحري|تجار|صادرات|واردات|كهرب)", r"itoobiy.*(deke?d|badda|tareen|ganacsi|marin)")),
    ("securite_maritime", _m(r"houthi", r"missile", r"drone", r"warship", r"\bnavy\b", r"naval", r"porte-avions", r"fregate",
                             r"blocus", r"blockade", DETROIT, r"seafarer", r"refus\w* .*red sea", r"attack", r"attaque", r"fires on",
                             r"\bstrikes?\b", r"حوثي", r"صاروخ", r"صواريخ", r"مسير", r"هجوم", r"هجمات", r"قصف", r"غارات", r"بارجة", r"حصار", r"عسكري", r"المندب",
                             r"xuuti", r"gantaal", r"weerar", r"duqe", r"cunaqabat", r"drone-?ka", r"ciidan")),
    ("commerce_fret", _m(r"freight", r"\bfret\b", r"suez", r"feeder", r"container", r"conteneur", r"insurance", r"assurance",
                         r"armateur", r"crise maritime", r"shipping", r"tanker", r"petrole", r"\boil\b", r"trade", r"commerce", r"transit",
                         r"شحن", r"تجار", r"نفط", r"السويس", r"حاوي", r"ganacs", r"xamuul", r"shidaal", r"xoolaha", r"dhoofi")),
    ("geopolitique", _m(r"accord", r"agree", r"talks", r"negoci", r"diplom", r"\bties\b", r"president", r"minist",
                        r"financ", r"\bfund\b", r"\bfad\b", r"invest", r"dangote", r"base militaire", r"strategique", r"\bdette\b",
                        r"million", r"milliard", r"billion", r"اتفاق", r"محادثات", r"رييس", r"وزير", r"استثمار", r"قاعدة", r"مليون", r"مليار",
                        r"heshiis", r"madaxwey", r"wasiir", r"maalgash", r"saldhig", r"iskaashi", r"milyan")),
]


def categorie(titre: str) -> str | None:
    """Catégorie du titre, ou None s'il ne concerne ni le port, ni ses approches, ni son corridor."""
    t = simple(titre)
    if not (_ZONE_DIRECTE.search(t) or _ZONE_LARGE.search(t) and _MARITIME.search(t)):
        return None
    return next((cle for cle, motif in _CATEGORIES if motif.search(t)), None)


# --- Effet et gravité ------------------------------------------------------------------

_SAISIE = r"seiz\w*|captur\w*|took control|take[sn]? (full )?control|tak(e|es|ing) over|overr[ua]n|s'empar\w*|pris le controle|prennent le controle|occup\w+|استول\w*|سيطر\w*|احتل\w*|احتجز\w*|qabsa\w*|la wareeg\w*|afduub\w*"
_ATTAQUE = r"attack\w*|attaqu\w*|missile\w*|drone\w*|strikes?\b|struck|frapp\w+|targeted|vis(e|es)\b|gunfight|gunfire|fires on|fusillade|explosi\w+|\bhit\b|هجوم|هجمات|صاروخ|صواريخ|مسير\w*|قصف|اطلاق نار|استهد\w*|ضرب\w*|weerar\w*|gantaal\w*|duqe\w*|beegsa\w*"
_INSTALLATION = r"\bport\b|terminal|\bpier\b|\bdock|ميناء|\bdeke?d"

_ARRET = _m(rf"({_SAISIE}|clos(e|ed|ure)|ferm\w+|blockad\w*|blocus).{{0,45}}({DETROIT}|strait|detroit)",
            rf"({DETROIT}|strait|detroit).{{0,45}}({_SAISIE}|closed|ferme|blockad|blocus)", rf"اغلاق.{{0,30}}({DETROIT})|({DETROIT}).{{0,30}}(اغلاق|xir)",
            rf"({_ATTAQUE}).{{0,40}}(port de djibouti|port of djibouti|djibouti port|doraleh|damerjog)")
_INTERRUPTION = _m(rf"({_ATTAQUE}).{{0,60}}({NAVIRES}|{_INSTALLATION})", rf"({NAVIRES}|{_INSTALLATION}).{{0,60}}({_ATTAQUE})",
                   r"blockade", r"blocus", r"hijack\w*", rf"({_SAISIE}).{{0,40}}({NAVIRES})", r"(reach|seiz|captur|occup)\w*.{0,40}\b(island|ile)\b",
                   r"\bsunk\b|\bcoule\b", r"حصار(?! (تعز|غزة))", r"غرق")
_PERTURBATION = _m(_ATTAQUE, _SAISIE, r"threat\w*", r"menac\w*", r"pirat\w*", r"pirac\w*", r"chang\w+ course", r"re-?rout\w+", r"derout\w+",
                   r"disrupt\w*", r"perturb\w*", r"refus\w*", r"\bgreve\b", r"walkout", r"delayed", r"bloque\w*", r"congest\w*",
                   r"crise", r"crisis", r"تهديد\w*", r"تهدد", r"تعطل", r"ازمة", r"قراصن\w*", r"burcad", r"hanjab\w*", r"xiisad\w*", r"carqalad\w*")
_GENE = _m(r"\brisk\w*", r"risque\w*", r"tension\w*", r"concern\w*", r"warn\w*", r"insecurit\w*", r"illicit", r"raise\w* .*cost", r"spark", r"تحذ\w*", r"مخاوف", r"توتر\w*", r"khatar\w*", r"digni\w*", r"cabsi")
_PASSE = _m(r"last year", r"l'an dernier", r"documentary", r"documentaire", r"\bannivers")  # fait ancien remis à la une
_ECHEC = _m(r"foil\w*", r"thwart\w*", r"repel\w*", r"repouss\w*", r"dejou\w*", r"tentative", r"attempt\w*", r"intercept\w*", r"downed", r"احباط", r"محاولة", r"اعتراض", r"fashil\w*", r"isku day\w*")

_FAVORABLE_NET = _m(r"(traffic|transits?|trafic|capacity|ship).{0,60}(highest|record|post-crisis high|plus haut)", r"(highest|record).{0,40}(traffic|transit|level)",
                    r"(lines|armateurs).{0,20}(back|return|retour)", r"profite aux ports djiboutiens", r"grand gagnant")
_FAVORABLE = _m(r"expan\w+", r"extension", r"invest\w*", r"approv\w+", r"approuv\w+", r"\bfund\b", r"financ\w+", r"inaugur\w+",
                r"launch\w*", r"agree\w*", r"accord", r"partner\w*", r"partenariat", r"growth", r"croissance", r"strengthen\w*",
                r"renforc\w+", r"bigger role", r"begin transh", r"transbord\w+", r"transship\w*", r"big league", r"bids?\b",
                r"cut .*cost", r"connect\w*", r"tests? new", r"interconnexion", r"توسع\w*", r"استثمار", r"اتفاق", r"تمويل", r"افتتاح", r"تعاون",
                r"ballaari\w*", r"maalgash\w*", r"heshiis\w*", r"iskaashi")


def gravite_titre(titre: str) -> int:
    """1 information, 2 gêne mineure, 3 perturbation, 4 interruption partielle, 5 arrêt ou attaque majeure."""
    t = simple(titre)
    if _FAVORABLE_NET.search(t) or _PASSE.search(t):
        return 1
    if _ARRET.search(t):
        g = 5
    elif _INTERRUPTION.search(t):
        g = 4
    elif _PERTURBATION.search(t):
        g = 3
    elif _GENE.search(t):
        g = 2
    else:
        return 1
    return min(g, 3) if _ECHEC.search(t) else g


def gravite_fait(titres: list[tuple[str, str]]) -> int:
    """Gravité d'un fait d'après ses (média, titre) : la plus haute décrite par au moins deux médias.

    Si un titre sur cinq parle d'un fait ancien (documentaire, anniversaire), les autres aussi, même sans le dire.
    """
    if sum(bool(_PASSE.search(simple(t))) for _, t in titres) >= max(1, len(titres) / 5):
        return 1
    par_media: dict[str, int] = {}
    for media, titre in titres:
        par_media[media] = max(par_media.get(media, 0), gravite_titre(titre))
    notes = sorted(par_media.values(), reverse=True) or [1]
    return notes[1] if len(notes) > 1 else notes[0]


def effet_titre(titre: str) -> str:
    t = simple(titre)
    if _FAVORABLE_NET.search(t):
        return "opportunite"
    if gravite_titre(titre) >= 2:
        return "risque"
    return "opportunite" if _FAVORABLE.search(t) else "neutre"


def proximite(titres: list[str], cat: str) -> str:
    t = simple(" ".join(titres))
    if cat == "operations_portuaires" and re.search(r"djibouti|doraleh|damerjog|جيبوتي|دورالي|jabuuti", t):
        return "port"
    if cat == "corridor_ethiopien" and re.search(r"djibouti|جيبوتي|jabuuti", t):
        return "zone"
    return "zone" if re.search(rf"{DETROIT}|red sea|mer rouge|aden|djibouti|البحر الاحمر|عدن|جيبوتي|badda cas|gacanka cad|jabuuti", t) else "regional"


# --- Mesures proposées -------------------------------------------------------------------

# catégorie -> (effet, gravité minimale, service, mesure, délai). À valider par les responsables du port.
MESURES = {
    "securite_maritime": [
        ("risque", 4, "Capitainerie", "Transmettre aux navires attendus les avis UKMTO et JMIC du jour, et leur demander leur route prévue.", "Sous 24 h"),
        ("risque", 4, "Sûreté portuaire", "Vérifier le niveau ISPS en vigueur avec l'autorité désignée et préparer le passage au niveau supérieur.", "Sous 24 h"),
        ("risque", 4, "Exploitation", "Préparer deux plans d'accostage : arrivées groupées et escales annulées.", "Sous 72 h"),
        ("risque", 3, "Direction commerciale", "Appeler les armateurs des escales à venir : déroutements, surprimes de guerre, besoins de transbordement.", "Sous 72 h"),
        ("risque", 2, "Capitainerie", "Relever les avis UKMTO et JMIC deux fois par jour.", "En continu"),
        ("opportunite", 1, "Direction commerciale", "Contacter les armateurs qui reviennent en mer Rouge pour proposer Djibouti en escale.", "Cette semaine"),
    ],
    "piraterie": [
        ("risque", 3, "Capitainerie", "Rappeler aux navires en partance pour le golfe d'Aden l'enregistrement volontaire et les bonnes pratiques BMP.", "Sous 24 h"),
        ("risque", 3, "Sûreté portuaire", "Renforcer la surveillance du mouillage et le contrôle des embarcations qui s'en approchent.", "Sous 24 h"),
    ],
    "operations_portuaires": [
        ("risque", 2, "Exploitation", "Faire le point sur les conteneurs en attente et l'occupation des parcs.", "Sous 24 h"),
        ("opportunite", 1, "Direction commerciale", "Informer les armateurs et les transitaires des nouvelles capacités et de leur calendrier.", "Cette semaine"),
    ],
    "corridor_ethiopien": [
        ("risque", 2, "Corridor et transit", "Confirmer avec l'EDR et les transitaires les départs des sept prochains jours.", "Sous 72 h"),
        ("opportunite", 1, "Corridor et transit", "Faire le point avec l'EDR et les chargeurs éthiopiens sur ce qui change pour leurs flux.", "Cette semaine"),
    ],
    "commerce_fret": [
        ("risque", 2, "Direction commerciale", "Comparer les taux de fret et les surprimes à ceux de la semaine passée.", "Sous 72 h"),
        ("opportunite", 1, "Direction commerciale", "Identifier les services de ligne que ce regain de trafic peut attirer.", "Cette semaine"),
    ],
    "geopolitique": [
        ("risque", 3, "Direction générale", "Préparer un point pour la tutelle sur les conséquences possibles pour le port.", "Sous 72 h"),
    ],
    "environnement": [
        ("risque", 3, "Capitainerie", "Contrôler l'amarrage des navires, la mise en sécurité des portiques et les consignes de mouillage.", "Sous 24 h"),
    ],
}
_DELAIS = ["Sous 24 h", "Sous 72 h", "Cette semaine", "En continu"]


def mesures(evenements: list[dict]) -> list[dict]:
    """Mesures appelées par les faits corroborés (3 médias au moins), les plus urgentes d'abord, sans doublon."""
    vues: dict[str, dict] = {}
    for ev in evenements:
        if ev.get("statut") in (None, "non_confirme"):
            continue
        for effet, mini, service, texte, delai in MESURES.get(ev.get("categorie"), []):
            if ev.get("effet") == effet and ev.get("gravite", 0) >= mini:
                m = vues.setdefault(texte, {"service": service, "mesure": texte, "delai": delai, "evenements": []})
                m["evenements"].append(ev)
    # « deux fois par jour » n'apporte rien quand la capitainerie transmet déjà les avis du jour
    fortes = {m["service"] for m in vues.values() if m["delai"] == "Sous 24 h"}
    return sorted((m for m in vues.values() if not (m["delai"] == "En continu" and m["service"] in fortes)),
                  key=lambda m: _DELAIS.index(m["delai"]))
