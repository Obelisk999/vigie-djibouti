"""Publier une nouvelle version de l'application Android : les téléphones la proposent au lancement suivant.

    python publier_apk.py --notes "Ce qui change"            compile l'APK (numéro de version + 1)
    python publier_apk.py --notes "..." --envoyer            ... et l'envoie sur le site en ligne (git push)

Le numéro monte à chaque publication (pubspec.yaml et app_flutter/lib/version.dart) : Android n'installe une mise à jour
que si son numéro est plus grand ET si elle est signée par la même clé (app_flutter/android/key.properties et
vigie-djibouti.jks : à garder précieusement, jamais envoyés). L'APK est déposé dans interface_web/telechargement/,
servi par le site à /app/vigie_djibouti.apk, et copié dans livrables/.

La compilation Android échoue si le chemin contient une virgule : on compile donc dans une copie (dossier vigie_app_build
de %LOCALAPPDATA%), gardée entre deux publications pour aller plus vite.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ICI = Path(__file__).resolve().parent
APP = ICI / "app_flutter"
DEPOT = ICI / "interface_web" / "telechargement"
LIVRABLES = ICI.parent / "livrables"
CHANTIER = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "vigie_app_build"
SORTIE = CHANTIER / "build" / "app" / "outputs" / "flutter-apk" / "app-arm64-v8a-release.apk"
GARDES = {"build", ".dart_tool", ".idea"}   # restent dans le chantier : compilation plus rapide


def flutter() -> str:
    f = shutil.which("flutter") or r"C:\flutter\bin\flutter.bat"
    if not Path(f).exists() and not shutil.which("flutter"):
        sys.exit("Flutter introuvable : installez-le (C:\\flutter) ou ajoutez-le au PATH.")
    return f


def numeroter(garder: bool) -> tuple[str, int]:
    """Monte la version (1.1.0+2 -> 1.1.1+3) et l'écrit dans pubspec.yaml et lib/version.dart."""
    pub = APP / "pubspec.yaml"
    t = pub.read_text(encoding="utf-8")
    m = re.search(r"^version:\s*(\d+)\.(\d+)\.(\d+)\+(\d+)\s*$", t, re.M)
    if not m:
        sys.exit("Version illisible dans pubspec.yaml (attendu : version: 1.2.3+4).")
    a, b, c, n = map(int, m.groups())
    if not garder:
        c, n = c + 1, n + 1
        pub.write_text(t[:m.start()] + f"version: {a}.{b}.{c}+{n}" + t[m.end():], encoding="utf-8")
    version = f"{a}.{b}.{c}"
    (APP / "lib" / "version.dart").write_text(
        "// Écrit par publier_apk.py à chaque nouvelle version : ne pas modifier à la main.\n"
        f"const versionApp = '{version}';\nconst numeroApp = {n};\n", encoding="utf-8")
    return version, n


def copier_chantier() -> None:
    CHANTIER.mkdir(parents=True, exist_ok=True)
    for e in APP.iterdir():
        if e.name in GARDES:
            continue
        cible = CHANTIER / e.name
        if cible.is_dir():
            shutil.rmtree(cible)
        elif cible.exists():
            cible.unlink()
        (shutil.copytree if e.is_dir() else shutil.copy2)(e, cible)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--notes", default="", help="ce qui change, montré sur le téléphone")
    p.add_argument("--garder", action="store_true", help="ne pas monter le numéro de version")
    p.add_argument("--envoyer", action="store_true", help="envoyer sur le site en ligne (git commit + push)")
    a = p.parse_args()

    if not (APP / "android" / "key.properties").exists():
        print("Attention : pas de clé de signature (android/key.properties). L'APK s'installera, mais pas par-dessus l'officiel.")
    version, numero = numeroter(a.garder)
    print(f"Version {version} (numéro {numero}) : compilation, quelques minutes…")
    copier_chantier()
    r = subprocess.run([flutter(), "build", "apk", "--release", "--split-per-abi", "--target-platform", "android-arm64"], cwd=CHANTIER)
    if r.returncode or not SORTIE.exists():
        sys.exit("La compilation a échoué : rien n'est publié.")

    DEPOT.mkdir(exist_ok=True)
    shutil.copy2(SORTIE, DEPOT / "vigie_djibouti.apk")
    (DEPOT / "version.json").write_text(json.dumps({"version": version, "numero": numero, "date": date.today().strftime("%d/%m/%Y"),
                                                    "notes": a.notes.strip()}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if LIVRABLES.exists():
        shutil.copy2(SORTIE, LIVRABLES / "Vigie_Djibouti.apk")
    print(f"APK prêt ({SORTIE.stat().st_size / 1e6:.1f} Mo) : {DEPOT / 'vigie_djibouti.apk'}")

    if not a.envoyer:
        print("Pour le mettre en ligne : python publier_apk.py --garder --envoyer (ou relancer publier_apk.bat).")
        return
    git = ["git", "-C", str(ICI)]
    subprocess.run(git + ["add", "interface_web/telechargement", "app_flutter/pubspec.yaml", "app_flutter/lib/version.dart"], check=True)
    subprocess.run(git + ["-c", "user.name=Vigie Djibouti", "-c", "user.email=vigie-djibouti@users.noreply.github.com",
                          "commit", "-q", "-m", f"Application {version} (numéro {numero})" + (f" : {a.notes.strip()}" if a.notes.strip() else "")], check=True)
    if subprocess.run(git + ["push", "-q", "origin", "main"]).returncode:
        sys.exit("L'envoi sur GitHub a échoué : vérifiez la connexion, puis : git push")
    print("Envoyé. Dans 1 à 4 minutes, le site propose la version", version, "et les téléphones la verront au prochain lancement.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
