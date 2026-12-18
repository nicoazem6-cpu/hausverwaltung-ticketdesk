"""Gemeinsame Helfer der Skripte: .env laden, HTTP-JSON-Aufrufe."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import envfile  # noqa: E402

envfile.load()


def brauche(name):
    wert = os.environ.get(name, "")
    if not wert:
        sys.exit(f"Fehler: {name} fehlt. Trage es in .env ein (Vorlage: .env.example).")
    return wert


def http_json(methode, url, daten=None, headers=None, timeout=330):
    host = urllib.parse.urlparse(url).hostname
    handler = urllib.request.ProxyHandler({}) if host in ("localhost", "127.0.0.1") else None
    opener = urllib.request.build_opener(*([handler] if handler else []))
    body = json.dumps(daten).encode("utf-8") if daten is not None else None
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method=methode)
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, {"fehler": text[:500]}
