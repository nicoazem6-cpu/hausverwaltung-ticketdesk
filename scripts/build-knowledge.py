#!/usr/bin/env python3
"""Holt Fehlercode-Seiten ueber die Olostep-API und speichert sie als Textdatei fuer Mazed.

    python3 scripts/build-knowledge.py

Quellen stehen in mazed/knowledge-sources.txt (Format: Hersteller | URL).
Ergebnis: mazed/knowledge/fehlercodes.txt. Diese Datei in Mazed hochladen.
"""
import os
import sys
from datetime import date

from common import ROOT, brauche, http_json

QUELLEN = os.path.join(ROOT, "mazed", "knowledge-sources.txt")
ZIEL = os.path.join(ROOT, "mazed", "knowledge", "fehlercodes.txt")
ERWARTET = ["Vaillant", "Viessmann", "Junkers"]


def quellen_lesen():
    out = []
    with open(QUELLEN, encoding="utf-8") as f:
        for zeile in f:
            zeile = zeile.strip()
            if not zeile or zeile.startswith("#") or "|" not in zeile:
                continue
            hersteller, url = [t.strip() for t in zeile.split("|", 1)]
            out.append((hersteller, url))
    return out


def hole_markdown(url):
    key = brauche("OLOSTEP_API_KEY")
    basis = os.environ.get("OLOSTEP_BASE_URL", "https://api.olostep.com")
    status, antwort = http_json("POST", f"{basis}/v1/scrapes",
                                {"url_to_scrape": url, "formats": ["markdown"]},
                                {"Authorization": f"Bearer {key}"})
    if status >= 400:
        raise RuntimeError(f"HTTP {status}: {str(antwort)[:300]}")
    text = (antwort.get("result") or {}).get("markdown_content") if isinstance(antwort, dict) else None
    if not text:
        raise RuntimeError("Antwort enthaelt kein markdown_content")
    return text


def main():
    quellen = quellen_lesen()
    if not quellen:
        sys.exit(f"Keine Quellen in {QUELLEN}")
    teile, ok = [], set()
    for hersteller, url in quellen:
        print(f"Hole {hersteller}: {url}")
        try:
            text = hole_markdown(url)
        except RuntimeError as e:
            print(f"  Fehler: {e}", file=sys.stderr)
            continue
        ok.add(hersteller)
        teile.append(f"# {hersteller}\nQuelle: {url}\nAbgerufen: {date.today().isoformat()}\n\n{text.strip()}\n")
        print(f"  {len(text)} Zeichen")
    if not teile:
        sys.exit("Keine Seite abgerufen, Datei nicht geschrieben.")
    kopf = ("Wissensdatei Fehlercodes Heizung und Therme.\n"
            "Nur Orientierung fuer die Ersteinschaetzung. Reparaturen an Gasgeraeten macht ausschliesslich ein Fachbetrieb.\n\n")
    os.makedirs(os.path.dirname(ZIEL), exist_ok=True)
    with open(ZIEL, "w", encoding="utf-8") as f:
        f.write(kopf + "\n\n".join(teile))
    print(f"Geschrieben: {ZIEL} ({os.path.getsize(ZIEL) // 1024} KB)")
    for h in ERWARTET:
        if h not in ok:
            print(f"Warnung: Fuer {h} liegt keine Seite vor. Quelle in knowledge-sources.txt pruefen.", file=sys.stderr)


if __name__ == "__main__":
    main()
