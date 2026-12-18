#!/usr/bin/env python3
"""Holt Google-Maps-Ergebnisse ueber die Apify-API und importiert sie als Firmen.

    python3 scripts/import-firms.py                # Suchen: Installateur Wien, Elektriker Wien, Glaser Wien
    python3 scripts/import-firms.py --limit 10     # weniger Treffer pro Suche (billiger)
    python3 scripts/import-firms.py --csv-only     # nur CSV schreiben, nicht in die lokale DB importieren

Schreibt immer output/firms-apify.csv. Fuer die Online-Version diese CSV auf der Seite "CSV-Import" hochladen,
denn dieses Skript greift nur auf die lokale Datenbank (DB_PATH) zu.
Importierte Firmen sind nie Stammhandwerker und haben keinen Notdienst. Das danach in der Firmenliste setzen.
"""
import argparse
import csv
import os
import sys

from common import ROOT, brauche, http_json

STANDARD_SUCHEN = ["Installateur Wien", "Elektriker Wien", "Glaser Wien"]


def flatten(wert, praefix="", out=None):
    """{'emails': ['a@b.at']} wird zu {'emails/0': 'a@b.at'}, wie im CSV-Export von Apify."""
    out = {} if out is None else out
    if isinstance(wert, dict):
        for k, v in wert.items():
            flatten(v, f"{praefix}/{k}" if praefix else k, out)
    elif isinstance(wert, list):
        for i, v in enumerate(wert):
            flatten(v, f"{praefix}/{i}", out)
    else:
        out[praefix] = "" if wert is None else str(wert)
    return out


def hole(suche, limit, kontakte):
    token = brauche("APIFY_TOKEN")
    basis = os.environ.get("APIFY_BASE_URL", "https://api.apify.com")
    actor = os.environ.get("APIFY_ACTOR", "compass~crawler-google-places")
    eingabe = {"searchStringsArray": [suche], "maxCrawledPlacesPerSearch": limit,
               "language": "de", "countryCode": "at"}
    if kontakte:
        eingabe["scrapeContacts"] = True  # kostenpflichtige Kontaktanreicherung, liefert E-Mail-Adressen
    url = f"{basis}/v2/acts/{actor}/run-sync-get-dataset-items?token={token}"
    status, antwort = http_json("POST", url, eingabe)
    if status >= 400 or not isinstance(antwort, list):
        raise RuntimeError(f"Apify antwortete mit HTTP {status}: {str(antwort)[:300]}")
    return antwort


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=25, help="Treffer pro Suche (Standard 25)")
    ap.add_argument("--suche", action="append", help="eigene Suche, mehrfach moeglich")
    ap.add_argument("--ohne-kontakte", action="store_true", help="ohne Kontaktanreicherung (keine E-Mails)")
    ap.add_argument("--csv-only", action="store_true", help="nur CSV schreiben")
    a = ap.parse_args()

    zeilen = []
    for suche in a.suche or STANDARD_SUCHEN:
        print(f"Hole: {suche} ...")
        try:
            items = hole(suche, a.limit, not a.ohne_kontakte)
        except RuntimeError as e:
            print(f"  Fehler: {e}", file=sys.stderr)
            if not a.ohne_kontakte:
                print("  Tipp: mit --ohne-kontakte erneut versuchen.", file=sys.stderr)
            continue
        print(f"  {len(items)} Treffer")
        zeilen += [flatten(i) for i in items if isinstance(i, dict)]
    if not zeilen:
        sys.exit("Keine Daten erhalten, nichts importiert.")

    os.makedirs(os.path.join(ROOT, "output"), exist_ok=True)
    pfad = os.path.join(ROOT, "output", "firms-apify.csv")
    spalten = sorted({k for z in zeilen for k in z})
    with open(pfad, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=spalten)
        w.writeheader()
        w.writerows(zeilen)
    print(f"CSV geschrieben: {pfad}")
    if a.csv_only:
        return

    import app
    app.init_db(seed=False)
    db = app.get_db()
    with db:
        stat = app.csv_importieren(db, zeilen)
    db.close()
    print(f"Importiert in {app.DB_PATH}: neu {stat['neu']}, doppelt {stat['doppelt']}, "
          f"geschlossen {stat['geschlossen']}, ohne Name {stat['ohne_name']}, ohne E-Mail {stat['ohne_email']}")


if __name__ == "__main__":
    main()
