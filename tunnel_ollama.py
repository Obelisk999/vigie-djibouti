"""Relie la version en ligne de Vigie Djibouti aux modèles locaux de ce PC (Ollama).

Un relais local, protégé par un jeton tiré au hasard à chaque lancement, laisse passer
seulement ce dont l'agent a besoin (comparer des titres, écrire), puis un tunnel Cloudflare
gratuit, sans compte, le rend joignable depuis Render. Le script affiche l'adresse à coller
dans Render (Environment, variable OLLAMA_URL). Ctrl+C arrête tout.
"""

from __future__ import annotations

import base64
import hmac
import http.client
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OLLAMA = ("127.0.0.1", 11434)
PORT = 11435
CHEMINS = {"/api/version", "/api/tags", "/api/show", "/api/embed", "/api/chat"}   # ni téléchargement ni suppression de modèle
JETON = secrets.token_urlsafe(24)
ATTENDU = "Basic " + base64.b64encode(f"vigie:{JETON}".encode()).decode()


class Relais(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _refuser(self, code: int) -> None:
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def _relayer(self) -> None:
        try:
            taille = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._refuser(400)
        if taille > 5_000_000:
            return self._refuser(413)
        corps = self.rfile.read(taille) if taille else None
        if not hmac.compare_digest(self.headers.get("Authorization", ""), ATTENDU):
            return self._refuser(401)
        if self.path.split("?")[0] not in CHEMINS:
            return self._refuser(403)
        amont = http.client.HTTPConnection(*OLLAMA, timeout=1800)
        try:
            amont.request(self.command, self.path, body=corps, headers={"Content-Type": "application/json"})
            r = amont.getresponse()
        except OSError:
            amont.close()
            return self._refuser(502)
        self.send_response(r.status)
        self.send_header("Content-Type", r.getheader("Content-Type", "application/json"))
        self.send_header("Transfer-Encoding", "chunked")   # les réponses d'Ollama arrivent mot à mot
        self.end_headers()
        try:
            while bloc := r.read1(65536):
                self.wfile.write(b"%X\r\n%s\r\n" % (len(bloc), bloc))
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        finally:
            amont.close()

    do_GET = do_POST = _relayer

    def log_message(self, format: str, *args) -> None:
        if len(args) >= 2:
            print(f"  {self.command} {self.path.split('?')[0]} : {args[1]}", flush=True)


def _cloudflared() -> str | None:
    connus = [Path(r"C:\Program Files (x86)\cloudflared\cloudflared.exe"), Path(r"C:\Program Files\cloudflared\cloudflared.exe")]
    return shutil.which("cloudflared") or next((str(p) for p in connus if p.exists()), None)


def main() -> int:
    try:
        http.client.HTTPConnection(*OLLAMA, timeout=3).request("GET", "/api/version")
    except OSError:
        print("Ollama ne répond pas : ouvrez l'application Ollama, puis relancez.")
        return 1
    exe = _cloudflared()
    if not exe:
        print("cloudflared n'est pas installé. Installez-le une fois, dans un terminal :")
        print("    winget install --id Cloudflare.cloudflared")
        print("puis relancez ce script.")
        return 1

    serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Relais)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    # http2 passe par le port 443 : certains réseaux bloquent QUIC, le protocole par défaut de cloudflared
    tunnel = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", f"http://127.0.0.1:{PORT}"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print("Ouverture du tunnel (quelques secondes)...")
    lignes: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lignes.put(l) for l in tunnel.stderr] + [lignes.put(None)], daemon=True).start()
    adresse, relie, erreurs, fin = None, False, [], time.monotonic() + 90
    while not relie and time.monotonic() < fin:
        try:
            ligne = lignes.get(timeout=1)
        except queue.Empty:
            continue
        if ligne is None:
            break
        if m := re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", ligne):
            adresse = m.group(0)
        relie = "Registered tunnel connection" in ligne
        if " ERR " in ligne:
            erreurs.append(ligne.strip())
    if not (adresse and relie):
        print("Le tunnel ne s'est pas ouvert. Vérifiez la connexion Internet, puis relancez.")
        for e in erreurs[-3:]:
            print("   ", e[:200])
        tunnel.terminate()
        serveur.shutdown()
        return 1
    threading.Thread(target=lambda: [lignes.get() for _ in iter(int, 1)], daemon=True).start()   # vide les messages de cloudflared

    print()
    print("Tunnel ouvert. Dans Render (vigie-djibouti, Environment), donnez à OLLAMA_URL la valeur :")
    print()
    print(f"    https://vigie:{JETON}@{adresse.removeprefix('https://')}")
    print()
    print("Enregistrez : le site redémarre en une minute environ, puis « Local » apparaît dans « Nouvelle analyse ».")
    print("Cette adresse change à chaque lancement. Gardez cette fenêtre ouverte ; Ctrl+C pour arrêter.")
    print()
    try:
        tunnel.wait()
    except KeyboardInterrupt:
        pass
    finally:
        tunnel.terminate()
        serveur.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
