"""Qui parle ? Les médias ne se valent pas tous, et certains recopient la même dépêche.

Deux règles, lisibles et modifiables :
  - un blog ou une plateforme ouverte à tous ne compte pas comme une source ;
  - deux titres presque identiques viennent de la même dépêche : ils comptent pour une seule source.

Le classement ci-dessous est fait à la main. Il dit quel type de média parle, pas s'il dit vrai.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

import config
import referentiel

FAMILLES = {
    "reference": "Agence, grand média ou organisme officiel",
    "specialise": "Presse maritime ou économique spécialisée",
    "local": "Presse de la région",
    "conflit": "Média d'une partie au conflit : à recouper",
    "autre": "Média non classé",
    "blog": "Blog ou plateforme ouverte : non compté",
}

_REFERENCE = """reuters.com afp.com apnews.com bbc.com bbc.co.uk lemonde.fr lefigaro.fr liberation.fr lexpress.fr rfi.fr france24.com
tv5monde.com rtbf.be lalibre.be dhnet.be lorientlejour.com mediapart.fr jeuneafrique.com nytimes.com washingtonpost.com wsj.com ft.com
bloomberg.com economist.com theguardian.com independent.co.uk telegraph.co.uk cnn.com nbcnews.com cbsnews.com abcnews.go.com npr.org voanews.com
dw.com aljazeera.com aljazeera.net middleeasteye.net arabnews.com arabnews.pk skynewsarabia.com asharq.com aawsat.com alarabiya.net almayadeen.net
jpost.com timesofisrael.com ynetnews.com haaretz.com ahram.org.eg aa.com.tr xinhuanet.com news.cn nhk.or.jp kyodonews.net yna.co.kr
thehindu.com indiatimes.com indiatoday.in straitstimes.com scmp.com euronews.com elpais.com spiegel.de theconversation.com
imo.org un.org unctad.org worldbank.org imf.org afdb.org ukmto.org eunavfor.eu europa.eu maritime.dot.gov centcom.mil ifa.gov.et""".split()
_SPECIALISE = """gcaptain.com maritime-executive.com splash247.com lloydslist.com tradewindsnews.com hellenicshippingnews.com seatrade-maritime.com
safety4sea.com marinelink.com marineinsight.com theloadstar.com joc.com bairdmaritime.com meretmarine.com shippingtelegraph.com porttechnology.org
container-news.com combinedmaritimeforces.com dataportuaria.ar agenceecofin.com boursorama.com businessinsider.com cnbc.com energynow.com
naval-news.com navalnews.com defenceweb.co.za defence-blog.com usni.org kuehne-nagel.com maersk.com hapag-lloyd.com dryad.global ambrey.com
businesstimes.cn agbi.com enterpriseam.com investing.com ceo.com.pl freightwaves.com ship-technology.com worldcargonews.com""".split()
_LOCAL = """adi.dj lanation.dj rtd.dj alqarn.dj hiiraan.com garoweonline.com horseedmedia.net caasimada.net radiomuqdisho.so sonna.so goobjoog.com
somaliguardian.com jowhar.com hornobserver.com hornreview.org addisstandard.com capitalethiopia.com thereporterethiopia.com fanamc.com
etbusinessview.com ena.et birrmetrics.com allafrica.com africanews.com africa24tv.com apanews.net nilepost.co.ug theeastafrican.co.ke
eastleighvoice.co.ke almasdaronline.com yemenmonitor.com sabanew.net adengad.net southyemen.net egypttoday.com dailynewsegypt.com
madagascar-tribune.com lexpress.mg lsi-africa.com lanouvelletribune.info shabelle.net eritreahub.org""".split()
_CONFLIT = """saba.ye almasirah.net.ye almasirahnews.com presstv.ir tasnimnews.com irna.ir farsnews.ir iqna.ir mehrnews.com sana.sy
houseofsaud.com spa.gov.sa shabait.com""".split()
_BLOG = """substack.com medium.com wordpress.com blogspot.com mereja.com borkena.com vocal.media quora.com wikipedia.org britannica.com digg.com
limapagi.id inkl.com hotair.com""".split()

_FAMILLE = {d: f for f, liste in (("reference", _REFERENCE), ("specialise", _SPECIALISE), ("local", _LOCAL), ("conflit", _CONFLIT), ("blog", _BLOG))
            for d in liste}

SEUIL_DEPECHE = 0.90   # au-delà, deux titres sont la même dépêche, recopiée


def famille(domaine: str) -> str:
    if domaine.endswith((".gov", ".int", ".mil")):
        return "reference"
    return _FAMILLE.get(domaine, "autre")


def compte(domaine: str) -> bool:
    """Ce média peut-il servir de source ?"""
    return domaine not in config.AGREGATEURS and domaine != "inconnu" and famille(domaine) != "blog"


def _nu(titre: str) -> str:
    return re.sub(r"[^\w]+", " ", referentiel.simple(titre)).strip()


def meme_depeche(a: str, b: str) -> bool:
    a, b = _nu(a), _nu(b)
    if len(a) < 25 or len(b) < 25:
        return False
    return a == b or SequenceMatcher(None, a, b).ratio() >= SEUIL_DEPECHE
