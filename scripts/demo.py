#!/usr/bin/env python3
"""Simuliert drei Mazed-Anrufe: erst find-contractor, dann create_ticket.

    python3 scripts/demo.py
    python3 scripts/demo.py --url https://ticketdesk.example

Voraussetzung: Die App laeuft und es gibt Firmen (lokal mit Beispieldaten automatisch).
Fotos liegen in demo/ und werden von der App unter /demo/<datei> ausgeliefert.
"""
import argparse
import glob
import os
import sys

from common import ROOT, http_json



def foto(url, stamm):
    dateien = sorted(glob.glob(os.path.join(ROOT, "demo", stamm + ".*")))
    if not dateien:
        sys.exit(f"Kein Foto demo/{stamm}.* gefunden.")
    return f"{url.rstrip('/')}/demo/{os.path.basename(dateien[0])}"


def demo_tickets(url):
    """Felder exakt wie im Mazed-Tool create_ticket (docs/PROJEKT.md, Abschnitt 9.2)."""
    return [
        {   # 1. Therme per Fernhilfe gelöst, mit Fehlercode
            "adresse": "Beispielgasse 3, 1030 Wien", "stiege": "1", "top": "9", "name": "Elisabeth Wagner",
            "telefon": "+43 660 5550111", "sprache": "Deutsch", "kategorie": "Heizung", "dringlichkeit": "normal",
            "art": "Kleinreparatur", "geraet": "Vaillant ecoTEC", "fehlercode": "F.22",
            "befund": "Die Therme meldete F.22 (Wassermangel). Das Manometer zeigte 0,4 bar. Die Mieterin hat laut "
                      "Anleitung Wasser nachgefüllt, der Druck liegt jetzt bei 1,5 bar und die Heizung läuft wieder.",
            "pruefpunkte": [{"punkt": "Fehlercode am Display", "status": "auffällig", "foto_url": foto(url, "therme")},
                            {"punkt": "Wasserdruck am Manometer", "status": "in Ordnung", "foto_url": foto(url, "therme")},
                            {"punkt": "Gasgeruch", "status": "in Ordnung", "foto_url": ""}],
            "bereits_geloest": "ja",
            "zusammenfassung_deutsch": "Therme mit Fehlercode F.22 wegen zu niedrigem Wasserdruck. Durch Nachfüllen "
                                       "behoben, kein Technikereinsatz nötig.",
        },
        {   # 2. Kleinreparatur, Mieter spricht Türkisch
            "adresse": "Musterstraße 12, 1020 Wien", "stiege": "2", "top": "5", "name": "Mehmet Yildiz",
            "telefon": "+43 660 5550112", "sprache": "Türkisch", "kategorie": "Wasser", "dringlichkeit": "normal",
            "art": "Kleinreparatur", "geraet": "Siphon Waschbecken Bad", "fehlercode": "",
            "befund": "Der Siphon unter dem Waschbecken im Bad tropft an der Verschraubung. "
                      "Wasser sammelt sich im Unterschrank.",
            "pruefpunkte": [{"punkt": "Verschraubung am Siphon", "status": "auffällig", "foto_url": foto(url, "siphon")},
                            {"punkt": "Unterschrank durchfeuchtet", "status": "nicht erkennbar", "foto_url": ""},
                            {"punkt": "Absperrventil zugedreht", "status": "in Ordnung", "foto_url": ""}],
            "bereits_geloest": "nein",
            "zusammenfassung_deutsch": "Tropfender Siphon im Bad, Verschraubung vermutlich undicht.",
        },
        {   # 3. Größere Arbeit: Stammhandwerker plus zwei weitere Firmen
            "adresse": "Beispielgasse 3, 1030 Wien", "stiege": "1", "top": "8", "name": "Katarina Novak",
            "telefon": "+43 660 5550113", "sprache": "Deutsch", "kategorie": "Wasser", "dringlichkeit": "normal",
            "art": "größere Arbeit", "geraet": "", "fehlercode": "",
            "befund": "Handtellergroßer, wachsender Feuchtigkeitsfleck an der Badezimmerwand zur Nachbarwohnung. "
                      "Vermutlich undichte Leitung in der Wand.",
            "pruefpunkte": [{"punkt": "Feuchtigkeitsfleck an der Wand", "status": "auffällig", "foto_url": foto(url, "feuchtigkeit")},
                            {"punkt": "Schimmelgeruch", "status": "nicht erkennbar", "foto_url": ""},
                            {"punkt": "Wasserzähler bei geschlossenen Hähnen", "status": "auffällig", "foto_url": ""}],
            "bereits_geloest": "nein",
            "zusammenfassung_deutsch": "Wachsender Feuchtigkeitsfleck im Bad, Leitungsschaden möglich, Sanierung wahrscheinlich.",
        },
    ]


def firma_nennen(url, headers, ticket):
    """Wie der Agent mitten im Call: erst die Firma, dann das Ticket."""
    frage = {"kategorie": ticket["kategorie"], "adresse": ticket["adresse"],
             "dringlichkeit": ticket["dringlichkeit"], "art": ticket["art"]}
    status, antwort = http_json("POST", f"{url}/api/find-contractor", frage, headers, timeout=30)
    if status != 200 or not isinstance(antwort, dict):
        print(f"FEHLER find-contractor {ticket['kategorie']}: HTTP {status} {antwort}", file=sys.stderr)
        return ticket, False
    if antwort.get("found"):
        print(f"FIND {ticket['kategorie']}: {antwort['name']}, {antwort.get('telefon') or 'ohne Telefon'}"
              f", Notdienst {'ja' if antwort.get('notdienst') else 'nein'}")
        print(f"     {antwort.get('satz') or antwort.get('reaktionszeit')}")
        ticket = dict(ticket)
        ticket["match_token"] = antwort.get("match_token")
        ticket["contractor_id"] = antwort.get("contractor_id")
    else:
        print(f"FIND {ticket['kategorie']}: keine Firma. {antwort.get('satz')}")
    return ticket, True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=os.environ.get("APP_URL", "http://localhost:8000"))
    url = ap.parse_args().url.rstrip("/")
    key = os.environ.get("TICKET_API_KEY", "")
    headers = {"X-API-Key": key} if key else {}
    fehler = 0
    for t in demo_tickets(url):
        t, ok = firma_nennen(url, headers, t)
        if not ok:
            fehler += 1
            continue
        print(f"     find-contractor vor create_ticket ({t['kategorie']})")
        status, antwort = http_json("POST", f"{url}/api/tickets", t, headers, timeout=30)
        if status == 201:
            print(f"OK   {t['kategorie']} / {t['art']}: Ticket {antwort['id']}, Status '{antwort['status']}', "
                  f"Firma {antwort['zugewiesene_firma'] or 'keine'}, Entwürfe {antwort['anfrage_entwuerfe']}")
            print(f"     Mieterseite: {antwort['statusseite']}")
            if antwort["hinweis"]:
                print(f"     Hinweis: {antwort['hinweis']}")
        else:
            fehler += 1
            print(f"FEHLER {t['kategorie']}: HTTP {status} {antwort}", file=sys.stderr)
    sys.exit(1 if fehler else 0)


if __name__ == "__main__":
    main()
