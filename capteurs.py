"""Les capteurs : ce que la presse ne dit pas. Météo du port, état de la mer, poussière, séismes, image satellite du jour.

La presse ne parle presque jamais de météo à Djibouti : c'était un angle mort de l'agent. Quatre services publics, gratuits et sans clé :
  - Open-Meteo : vent, vagues et poussière, mesurés et prévus ;
  - USGS : les séismes (Djibouti est posé sur le rift de l'Afar) ;
  - NASA GIBS : la région vue du ciel, photographiée chaque jour par le satellite NOAA-20.

Le relevé est gardé 30 minutes. Une panne d'un service n'arrête jamais l'analyse.

    python capteurs.py
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

DOSSIER = Path(__file__).resolve().parent / "rapports" / "capteurs"
DUREE_CACHE_S = 30 * 60
PORT, DETROIT = (11.60, 43.14), (12.60, 43.33)
FUSEAU = "Africa/Djibouti"

# Seuils d'alerte, choisis par nous et à valider avec la capitainerie : (gêne, perturbation, arrêt probable)
SEUILS = {"rafale": (25, 34, 48), "vague": (1.5, 2.5, 4.0), "poussiere": (200, 400, 800), "seisme": (4.5, 5.5, 6.5)}
GRAVITE = (2, 3, 4)

_VENTS = ("nord", "nord-est", "est", "sud-est", "sud", "sud-ouest", "ouest", "nord-ouest")
_CIELS = ((0, "Ciel dégagé", "soleil"), (2, "Peu nuageux", "soleil-nuage"), (3, "Couvert", "nuage"), (48, "Brume", "brume"), (57, "Bruine", "pluie"),
          (67, "Pluie", "pluie"), (82, "Averses", "pluie"), (99, "Orage", "orage"))


def _json(url: str, **params) -> dict:
    r = requests.get(url, params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def _palier(nom: str, valeur: float | None) -> int:
    """0 : normal ; 1 à 3 : seuil franchi."""
    return 0 if valeur is None else sum(valeur >= s for s in SEUILS[nom])


def _meteo() -> dict:
    d = _json("https://api.open-meteo.com/v1/forecast", latitude=PORT[0], longitude=PORT[1], timezone=FUSEAU, wind_speed_unit="kn", forecast_days=5,
              current="temperature_2m,relative_humidity_2m,wind_speed_10m,wind_gusts_10m,wind_direction_10m,visibility,weather_code,is_day",
              daily="weather_code,temperature_2m_max,wind_gusts_10m_max,precipitation_sum")
    c, j = d["current"], d["daily"]
    ciel = lambda code: next((nom, icone) for maxi, nom, icone in _CIELS if code <= maxi)
    return {
        "heure": c["time"][11:16], "temperature": round(c["temperature_2m"]), "vent": round(c["wind_speed_10m"]), "rafale": round(c["wind_gusts_10m"]),
        "cap": round(c["wind_direction_10m"]), "direction": _VENTS[round(c["wind_direction_10m"] / 45) % 8], "humidite": round(c["relative_humidity_2m"]),
        "visibilite": round(min(c.get("visibility") or 0, 24000) / 1000), "ciel": ciel(c["weather_code"])[0], "icone": ciel(c["weather_code"])[1],
        "jour": bool(c["is_day"]),
        "prevision": [{"date": x, "ciel": ciel(w)[0], "icone": ciel(w)[1], "temperature": round(t), "rafale": round(g)}
                      for x, w, t, g in zip(j["time"], j["weather_code"], j["temperature_2m_max"], j["wind_gusts_10m_max"])],
    }


def _mer(lieu: tuple[float, float]) -> dict:
    d = _json("https://marine-api.open-meteo.com/v1/marine", latitude=lieu[0], longitude=lieu[1], timezone=FUSEAU, forecast_days=5,
              current="wave_height,wave_period", daily="wave_height_max")
    return {"vague": d["current"]["wave_height"], "periode": d["current"]["wave_period"], "prevue": d["daily"]["wave_height_max"]}


def _air() -> dict:
    d = _json("https://air-quality-api.open-meteo.com/v1/air-quality", latitude=PORT[0], longitude=PORT[1], timezone=FUSEAU, current="dust,pm10")
    return {"poussiere": round(d["current"]["dust"] or 0)}


def _seismes() -> list[dict]:
    depuis = (datetime.now(timezone.utc) - timedelta(days=14)).date().isoformat()
    d = _json("https://earthquake.usgs.gov/fdsnws/event/1/query", format="geojson", latitude=PORT[0], longitude=PORT[1], maxradiuskm=400,
              minmagnitude=3.5, starttime=depuis, orderby="magnitude", limit=5)
    return [{"magnitude": f["properties"]["mag"], "lieu": f["properties"]["place"],
             "date": datetime.fromtimestamp(f["properties"]["time"] / 1000, timezone.utc).date().isoformat()} for f in d["features"]]


def satellite() -> dict | None:
    """L'image la plus récente de la région (NASA, satellite NOAA-20), gardée une journée."""
    DOSSIER.mkdir(parents=True, exist_ok=True)
    for recul in (1, 2, 3):
        j = date.today() - timedelta(days=recul)
        fichier = DOSSIER / f"satellite_{j}.jpg"
        if not fichier.exists():
            try:
                r = requests.get("https://wvs.earthdata.nasa.gov/api/v1/snapshot", timeout=45, params={
                    "REQUEST": "GetSnapshot", "TIME": j.isoformat(), "BBOX": "10.5,41.5,14,45.5", "CRS": "EPSG:4326", "FORMAT": "image/jpeg",
                    "LAYERS": "VIIRS_NOAA20_CorrectedReflectance_TrueColor", "WIDTH": 1200, "HEIGHT": 1050})
                if r.status_code != 200 or len(r.content) < 40_000:   # image vide : le satellite n'est pas encore passé
                    continue
                fichier.write_bytes(r.content)
                for vieux in sorted(DOSSIER.glob("satellite_*.jpg"))[:-3]:
                    vieux.unlink()
            except requests.RequestException:
                continue
        return {"fichier": fichier.name, "date": j.isoformat(), "bbox": [10.5, 41.5, 14.0, 45.5]}
    return None


def _alertes(m: dict | None, mer: dict | None, air: dict | None, seismes: list[dict]) -> list[dict]:
    vagues = max([mer["vague"] or 0, *[v for v in mer["prevue"][:2] if v]]) if mer else None
    rafale = max(m["rafale"], *[p["rafale"] for p in m["prevision"][:2]]) if m else None
    secousse = max((s["magnitude"] for s in seismes), default=None)
    constats = [
        ("rafale", rafale, f"Rafales de {rafale} nœuds attendues sous 48 heures : surveiller les portiques et les amarres."),
        ("vague", vagues, f"Vagues de {str(vagues).replace('.', ',')} m au détroit sous 48 heures."),
        ("poussiere", (air or {}).get("poussiere"), f"Poussière en suspension : {(air or {}).get('poussiere')} µg/m³, visibilité réduite."),
        ("seisme", secousse, f"Séisme de magnitude {str(secousse).replace('.', ',')} à moins de 400 km : contrôler les quais."),
    ]
    return [{"capteur": nom, "palier": p, "gravite": GRAVITE[p - 1], "texte": texte, "categorie": "environnement", "poids": round(GRAVITE[p - 1] / 5, 2) if p > 1 else 0.0}
            for nom, valeur, texte in constats if (p := _palier(nom, valeur))]


def relever(force: bool = False) -> dict:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    cache = DOSSIER / "releve.json"
    try:
        garde = json.loads(cache.read_text(encoding="utf-8"))
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(garde["releve_le"])).total_seconds()
        if not force and age < DUREE_CACHE_S:
            return garde
    except (OSError, ValueError, KeyError):
        pass
    resultat, pannes = {}, []
    for nom, fonction, args in (("meteo", _meteo, ()), ("mer", _mer, (DETROIT,)), ("air", _air, ()), ("seismes", _seismes, ())):
        try:
            resultat[nom] = fonction(*args)
        except (requests.RequestException, KeyError, ValueError, TypeError):
            resultat[nom] = [] if nom == "seismes" else None
            pannes.append(nom)
    resultat |= {"alertes": _alertes(resultat["meteo"], resultat["mer"], resultat["air"], resultat["seismes"]), "pannes": pannes,
                 "satellite": satellite(), "releve_le": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if len(pannes) < 4:
        cache.write_text(json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")
    return resultat


if __name__ == "__main__":
    print(json.dumps(relever(force=True), ensure_ascii=False, indent=1))
