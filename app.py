#!/usr/bin/env python3
"""Hausverwaltung: Ticket-Zuordnung an Handwerksfirmen.

Start:  python3 app.py     danach im Browser: http://localhost:8000
Nur Python-Standardbibliothek, keine Installation weiterer Pakete noetig.
"""
import csv
import hmac
import html
import io
import json
import os
import re
import secrets
import sqlite3
import sys
import traceback
import urllib.parse
from datetime import datetime, timedelta
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Europe/Vienna")
except Exception:  # pragma: no cover
    TZ = None

import envfile
envfile.load()
import transkript

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEMO_DIR = os.path.join(BASE_DIR, "demo")
STATIC_DIR = os.path.join(BASE_DIR, "static")
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "hausverwaltung.db"))
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
API_KEY = os.environ.get("TICKET_API_KEY", "")  # leer = kein Schluessel noetig
DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "")  # leer = Dashboard ohne Passwort
VERWALTUNG = os.environ.get("VERWALTUNG_NAME", "Ihre Hausverwaltung")
DEFAULT_BASE = os.environ.get("BASE_URL", f"http://localhost:{PORT}")

ARTEN = {
    "kleinreparatur": "Kleinreparatur",
    "notfall": "Notfall",
    "groessere_arbeit": "Größere Arbeit",
}
DRINGLICHKEITEN = ["Notfall", "dringend", "normal"]
STATI = ["neu", "Firma beauftragt", "Angebote angefragt", "erledigt"]
PRUEF_STATI = ["in Ordnung", "auffällig", "nicht erkennbar"]

GEWERKE = {
    "Sanitär": ["sanitaer", "installat", "klempner", "heizung", "gas", "wasser",
                "rohr", "therme", "boiler", "abfluss", "wc", "armatur", "leitung",
                "siphon", "feucht"],
    "Elektro": ["elektr", "strom", "sicherung", "steckdose", "licht", "schalter"],
    "Schlüsseldienst": ["schluessel", "schloss", "schlosser"],
    "Maler": ["maler", "anstrich", "schimmel"],
    "Glaser": ["glaser", "glas", "verglasung"],
    "Dach": ["dach", "spengler"],
    "Tischler": ["tischler", "fenster", "schreiner"],
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS firmen (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  gewerk TEXT NOT NULL DEFAULT '',
  telefon TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  bezirke TEXT NOT NULL DEFAULT '',
  notdienst INTEGER NOT NULL DEFAULT 0,
  stamm INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tickets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token TEXT NOT NULL UNIQUE,
  erstellt TEXT NOT NULL,
  adresse TEXT NOT NULL,
  top TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL DEFAULT '',
  telefon TEXT NOT NULL DEFAULT '',
  sprache TEXT NOT NULL DEFAULT '',
  kategorie TEXT NOT NULL DEFAULT '',
  gewerk TEXT NOT NULL DEFAULT '',
  bezirk TEXT NOT NULL DEFAULT '',
  art TEXT NOT NULL,
  dringlichkeit TEXT NOT NULL DEFAULT 'normal',
  befund TEXT NOT NULL DEFAULT '',
  geraet TEXT NOT NULL DEFAULT '',
  fehlercode TEXT NOT NULL DEFAULT '',
  pruefpunkte TEXT NOT NULL DEFAULT '[]',
  fotos TEXT NOT NULL DEFAULT '[]',
  bereits_geloest INTEGER NOT NULL DEFAULT 0,
  zusammenfassung TEXT NOT NULL DEFAULT '',
  firma_id INTEGER REFERENCES firmen(id),
  status TEXT NOT NULL DEFAULT 'neu',
  hinweis TEXT NOT NULL DEFAULT '',
  informiert INTEGER NOT NULL DEFAULT 0,
  pruefen TEXT NOT NULL DEFAULT '',
  quelle TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS contractor_matches (
  token TEXT PRIMARY KEY,
  firma_id INTEGER NOT NULL REFERENCES firmen(id),
  erstellt TEXT NOT NULL,
  verwendet INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS anfragen (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticket_id INTEGER NOT NULL REFERENCES tickets(id),
  firma_id INTEGER NOT NULL REFERENCES firmen(id),
  betreff TEXT NOT NULL,
  text TEXT NOT NULL,
  freigegeben INTEGER NOT NULL DEFAULT 0,
  freigegeben_am TEXT
);
"""


# ---------------------------------------------------------------- Hilfen

def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def schluessel(s):
    """Kleinschreibung, Umlaute ausgeschrieben, nur Buchstaben und Ziffern."""
    s = str(s or "").strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def jetzt():
    n = datetime.now(TZ) if TZ else datetime.now()
    return n.strftime("%Y-%m-%d %H:%M:%S")


def zeit_anzeige(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M")
    except Exception:
        return s or ""


def gewerk_von(text):
    tokens = schluessel(text).split()
    for gewerk, woerter in GEWERKE.items():
        for t in tokens:
            if any(t.startswith(w) for w in woerter):
                return gewerk
    return None


def bezirk_tokens(text):
    """Zerlegt Bezirks- oder PLZ-Angaben in vergleichbare Marken.
    Wiener PLZ 1020 wird zu Bezirk 2. Andere 4-stellige PLZ bleiben erhalten."""
    out = set()
    for m in re.findall(r"\d+", str(text or "")):
        n = int(m)
        if len(m) == 4 and 1010 <= n <= 1230 and n % 10 == 0:
            out.add(str((n // 10) % 100))
        elif len(m) == 4:
            out.add(m)
        elif 1 <= n <= 23:
            out.add(str(n))
    return out


def ticket_bezirk(adresse, bezirk_angabe):
    if bezirk_angabe:
        return bezirk_tokens(bezirk_angabe)
    m = re.search(r"\b(\d{4})\b", adresse or "")
    if m:
        return bezirk_tokens(m.group(1))
    # Ohne PLZ: "10., Simmeringer Hauptstraße" meint den 10. Bezirk, nicht die Hausnummer.
    m = re.search(r"(?:^|[\s,])(\d{1,2})\s*\.", adresse or "")
    if m and 1 <= int(m.group(1)) <= 23:
        return {str(int(m.group(1)))}
    return set()


def firma_deckt_bezirk(firma, tokens):
    if "alle" in schluessel(firma["bezirke"]).split():
        return True
    return bool(bezirk_tokens(firma["bezirke"]) & tokens)


def ist_notfall(t):
    return t["art"] == "notfall" or t["dringlichkeit"] == "Notfall"


def art_effektiv(art, dringlichkeit):
    """Im Mazed-Schema steckt der Notfall in der Dringlichkeit. Dann kein Angebotsvergleich."""
    return "notfall" if dringlichkeit == "Notfall" else art


def gewerk_ermitteln(kategorie, gewerk=""):
    """Nur Kategorie oder ein gesetztes Gewerk. Der Befund darf die Zuordnung nicht verschieben."""
    return (gewerk or "").strip() or gewerk_von(kategorie) or ""


REAKTION = {
    "Notfall": "innerhalb von 2 Stunden",
    "dringend": "heute",
    "normal": "innerhalb von 2 Werktagen",
}


def reaktionszeit_satz(dringlichkeit, name):
    phrase = REAKTION.get(dringlichkeit, REAKTION["normal"])
    return f"Der Stammhandwerker {name} meldet sich {phrase}."


KEIN_STAMM = ("Für dieses Gewerk und diesen Bezirk ist kein Stammhandwerker hinterlegt. "
              "Sagen Sie dem Mieter, dass sich die Hausverwaltung meldet. Nennen Sie keine Firma.")
KEIN_GEWERK = ("Die Kategorie lässt sich keinem Gewerk zuordnen. Es gibt deshalb keinen Stammhandwerker. "
               "Sagen Sie dem Mieter, dass sich die Hausverwaltung meldet. Nennen Sie keine Firma.")


def gueltige_url(u):
    try:
        p = urllib.parse.urlparse(u)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def foto_url(u, base):
    if u.startswith("/"):
        return base.rstrip("/") + u
    return u


# ---------------------------------------------------------------- Datenbank

def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


# ---------------------------------------------------------------- Validierung Ticket

def _s(v, n=5000):
    return str(v).strip()[:n] if v is not None else ""


def bool_von(v):
    if isinstance(v, bool):
        return v
    return schluessel(v) in ("ja", "true", "1", "yes", "j")


def art_von(v):
    k = schluessel(v)
    if "notfall" in k:
        return "notfall"
    if "klein" in k:
        return "kleinreparatur"
    if "groe" in k or "gross" in k:
        return "groessere_arbeit"
    return None


def dringlichkeit_von(v):
    k = schluessel(v)
    return {"notfall": "Notfall", "dringend": "dringend", "normal": "normal"}.get(k)


def pruef_status_von(v):
    k = schluessel(v)
    if k in ("in ordnung", "ok", "okay", "i o"):
        return "in Ordnung"
    if k in ("auffaellig", "auffallig"):
        return "auffällig"
    if k in ("nicht erkennbar", "unklar"):
        return "nicht erkennbar"
    return None


def validiere_ticket(d):
    """Gibt (sauberes_dict, fehlerliste) zurueck."""
    fehler = []
    if not isinstance(d, dict):
        return None, ["Der Body muss ein JSON-Objekt sein."]
    c = {}
    c["adresse"] = _s(d.get("adresse"), 300)
    if not c["adresse"]:
        fehler.append("adresse fehlt.")
    stiege = _s(d.get("stiege"), 30)
    if schluessel(stiege) in ("unbekannt", "nicht erkennbar", "keine", "keine stiege"):
        stiege = ""  # Platzhalter aus den Mazed-Standardwerten nicht als Stiege speichern
    if c["adresse"] and stiege:
        c["adresse"] += f", Stiege {stiege}"
    c["art"] = art_von(d.get("art"))
    if not c["art"]:
        fehler.append("art fehlt oder ist ungültig (erlaubt: kleinreparatur, notfall, groessere_arbeit).")
    if d.get("dringlichkeit") in (None, ""):
        c["dringlichkeit"] = "normal"
    else:
        c["dringlichkeit"] = dringlichkeit_von(d.get("dringlichkeit"))
        if not c["dringlichkeit"]:
            fehler.append("dringlichkeit ungültig (erlaubt: Notfall, dringend, normal).")
    for f, n in (("top", 50), ("name", 200), ("telefon", 60), ("sprache", 60),
                 ("kategorie", 200), ("gewerk", 100), ("bezirk", 100), ("befund", 5000),
                 ("geraet", 300), ("fehlercode", 100), ("zusammenfassung", 5000)):
        c[f] = _s(d.get(f), n)
    if not c["zusammenfassung"]:
        c["zusammenfassung"] = _s(d.get("zusammenfassung_deutsch"), 5000)
    c["bereits_geloest"] = bool_von(d.get("bereits_geloest"))

    punkte = []
    pp = d.get("pruefpunkte") or []
    if isinstance(pp, str):  # Mazed-Variablen kommen als Text an, z. B. "[]" oder '[{"punkt": ...}]'
        try:
            pp = json.loads(pp) or []
        except ValueError:
            fehler.append("pruefpunkte ist ein Text, aber kein gültiges JSON.")
            pp = []
    if isinstance(pp, dict):
        pp = [{"punkt": k, "status": v} for k, v in pp.items()]
    if not isinstance(pp, list):
        fehler.append("pruefpunkte muss eine Liste oder ein Objekt sein.")
        pp = []
    for i, p in enumerate(pp[:50]):
        if not isinstance(p, dict):
            fehler.append(f"pruefpunkte[{i}] muss ein Objekt mit punkt und status sein.")
            continue
        name = _s(p.get("punkt") or p.get("name") or p.get("pruefpunkt"), 300)
        st = pruef_status_von(p.get("status"))
        if not name:
            fehler.append(f"pruefpunkte[{i}]: punkt fehlt.")
        if not st:
            fehler.append(f"pruefpunkte[{i}]: status ungültig (erlaubt: in Ordnung, auffällig, nicht erkennbar).")
        foto = _s(p.get("foto_url") or p.get("foto"), 2000)
        if foto and not gueltige_url(foto):
            fehler.append(f"pruefpunkte[{i}]: foto_url ist keine gültige http(s)-URL.")
            foto = ""
        if name and st:
            eintrag = {"punkt": name, "status": st}
            if foto:
                eintrag["foto"] = foto
            punkte.append(eintrag)
    c["pruefpunkte"] = punkte

    fotos = d.get("fotos") or []
    if isinstance(fotos, str):
        fotos = [fotos]
    if not isinstance(fotos, list):
        fehler.append("fotos muss eine Liste von URLs sein.")
        fotos = []
    sauber = []
    for i, u in enumerate(fotos[:20]):
        u = _s(u, 2000)
        if not gueltige_url(u):
            fehler.append(f"fotos[{i}] ist keine gültige http(s)-URL.")
        else:
            sauber.append(u)
    for p in punkte:  # Screenshots der Pruefpunkte gehoeren auch in die Fotoliste
        if p.get("foto") and p["foto"] not in sauber and len(sauber) < 20:
            sauber.append(p["foto"])
    c["fotos"] = sauber
    c["match_token"] = _s(d.get("match_token"), 80)
    cid = d.get("contractor_id")
    c["contractor_id"] = None if cid in (None, "") else cid
    return c, fehler


# ---------------------------------------------------------------- Zuordnung & Mail

def mail_bauen(t, firma, base):
    z = ["Sehr geehrte Damen und Herren,", ""]
    ort = t["adresse"] + (f", Top {t['top']}" if t["top"] else "")
    z.append(f"für das Objekt {ort} bitten wir Sie um ein unverbindliches Angebot.")
    z.append("")
    z.append("Befund:")
    z.append(t["befund"] or t["zusammenfassung"] or "(kein Befund erfasst)")
    if t["geraet"] or t["fehlercode"]:
        z.append("")
        if t["geraet"]:
            z.append(f"Gerät: {t['geraet']}")
        if t["fehlercode"]:
            z.append(f"Fehlercode: {t['fehlercode']}")
    punkte = json.loads(t["pruefpunkte"])
    if punkte:
        z.append("")
        z.append("Geprüfte Punkte:")
        for p in punkte:
            z.append(f"- {p['punkt']}: {p['status']}" + (f" (Foto: {foto_url(p['foto'], base)})" if p.get("foto") else ""))
    fotos = json.loads(t["fotos"])
    z.append("")
    if fotos:
        z.append("Fotos:")
        for u in fotos:
            z.append(f"- {foto_url(u, base)}")
    else:
        z.append("Fotos liegen nicht vor.")
    z += ["", "Bitte senden Sie Ihr Angebot als Antwort auf diese E-Mail. "
              "Einen Besichtigungstermin koordinieren wir gerne mit Ihnen.",
          "", "Freundliche Grüße", VERWALTUNG]
    betreff = f"Anfrage Angebot: {t['kategorie'] or t['gewerk'] or 'Arbeiten'}, {t['adresse']}"
    return betreff, "\n".join(z)


def waehle_stamm(firmen, gewerk, tokens, notfall):
    """Dieselbe Auswahl wie die Ticket-Zuordnung. Gibt (firma oder None, Hinweise, passende Firmen) zurueck."""
    passend = [f for f in firmen if gewerk_von(f["gewerk"]) == gewerk]
    stamm = [f for f in passend if f["stamm"]]
    hinweise = []
    gewaehlt = None
    if notfall:
        stufe1 = [f for f in stamm if f["notdienst"] and firma_deckt_bezirk(f, tokens)]
        stufe2 = [f for f in stamm if f["notdienst"]]
        if stufe1:
            gewaehlt = stufe1[0]
        elif stufe2:
            gewaehlt = stufe2[0]
            hinweise.append(f"Stammhandwerker mit Notdienst liegt nicht im erkannten Bezirk "
                            f"(Bezirk {', '.join(sorted(tokens, key=int)) or 'unbekannt'}). Bitte telefonisch klären.")
    else:
        stufe1 = [f for f in stamm if firma_deckt_bezirk(f, tokens)]
        if stufe1:
            gewaehlt = stufe1[0]
    if not gewaehlt:
        bz = ", ".join(sorted(tokens, key=int)) or "unbekannt"
        if notfall:
            hinweise.append(f"Kein Stammhandwerker mit Notdienst für {gewerk} hinterlegt.")
        else:
            if not tokens:
                hinweise.append("Kein Bezirk bzw. keine PLZ erkannt.")
            hinweise.append(f"Kein passender Stammhandwerker für {gewerk} im Bezirk {bz} gefunden. Bitte manuell zuweisen.")
    return gewaehlt, hinweise, passend


def firma_aus_verknuepfung(db, match_token, contractor_id):
    """Firma aus dem vorigen find-contractor-Aufruf. Token gewinnt vor der Nummer."""
    token = _s(match_token, 80)
    if token:
        row = db.execute("SELECT firma_id FROM contractor_matches WHERE token=?", (token,)).fetchone()
        if row:
            db.execute("UPDATE contractor_matches SET verwendet=1 WHERE token=?", (token,))
            return row["firma_id"]
    if contractor_id in (None, ""):
        return None
    try:
        cid = int(contractor_id)
    except (TypeError, ValueError):
        return None
    if cid > 0 and db.execute("SELECT 1 FROM firmen WHERE id=?", (cid,)).fetchone():
        return cid
    return None


def zuordnen(db, ticket_id, base, match_token="", contractor_id=None):
    """Weist Firma zu und erzeugt ggf. Anfrage-Entwuerfe. Gibt Hinweistext zurueck."""
    t = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if t["status"] == "erledigt":
        return "Ticket ist erledigt, keine Zuordnung."
    freigegeben = db.execute(
        "SELECT COUNT(*) FROM anfragen WHERE ticket_id=? AND freigegeben=1", (ticket_id,)).fetchone()[0]
    if freigegeben:
        return "Es gibt bereits freigegebene Anfragen, keine automatische Neuzuordnung."
    db.execute("DELETE FROM anfragen WHERE ticket_id=? AND freigegeben=0", (ticket_id,))
    db.execute("UPDATE tickets SET firma_id=NULL, informiert=0 WHERE id=?", (ticket_id,))
    if t["status"] != "neu":
        db.execute("UPDATE tickets SET status='neu' WHERE id=?", (ticket_id,))

    feste_id = firma_aus_verknuepfung(db, match_token, contractor_id)
    if t["bereits_geloest"] and not feste_id:
        hinweis = ("Als bereits gelöst gemeldet. Keine automatische Zuordnung. "
                   "Bitte prüfen und ggf. auf erledigt setzen.")
        db.execute("UPDATE tickets SET hinweis=? WHERE id=?", (hinweis, ticket_id))
        return hinweis

    gew = gewerk_ermitteln(t["kategorie"], t["gewerk"])
    if gew and gew != t["gewerk"]:
        db.execute("UPDATE tickets SET gewerk=? WHERE id=?", (gew, ticket_id))
    tokens = ticket_bezirk(t["adresse"], t["bezirk"])
    firmen = db.execute("SELECT * FROM firmen ORDER BY id").fetchall()
    hinweise = []
    gewaehlt = None
    informiert = 0
    passend = []
    einsatz = art_effektiv(t["art"], t["dringlichkeit"])

    if feste_id:
        row = db.execute("SELECT * FROM firmen WHERE id=?", (feste_id,)).fetchone()
        if row:
            gewaehlt = row
            informiert = 1
        else:
            hinweise.append("Die im Gespräch genannte Firma ist nicht mehr hinterlegt. Es wird neu zugeordnet.")
    if not gewaehlt:
        if not gew:
            hinweis = "Gewerk nicht erkannt. Bitte Firma manuell zuweisen."
            db.execute("UPDATE tickets SET hinweis=? WHERE id=?", (hinweis, ticket_id))
            return hinweis
        gewaehlt, extra, passend = waehle_stamm(firmen, gew, tokens, einsatz == "notfall")
        hinweise.extend(extra)
    elif gew:
        passend = [f for f in firmen if gewerk_von(f["gewerk"]) == gew]

    if gewaehlt:
        db.execute("UPDATE tickets SET firma_id=?, informiert=? WHERE id=?",
                   (gewaehlt["id"], informiert, ticket_id))
        if einsatz in ("notfall", "kleinreparatur") and not t["bereits_geloest"]:
            db.execute("UPDATE tickets SET status='Firma beauftragt' WHERE id=?", (ticket_id,))

    if t["bereits_geloest"] and informiert:
        hinweise.insert(0, "Als bereits gelöst gemeldet. Die im Gespräch genannte Firma ist vermerkt.")

    if einsatz == "groessere_arbeit" and not t["bereits_geloest"]:
        t = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        kand = [f for f in passend if not gewaehlt or f["id"] != gewaehlt["id"]]
        kand.sort(key=lambda f: (not firma_deckt_bezirk(f, tokens), f["id"]))
        # Firmen ohne E-Mail nach hinten, damit Entwuerfe versendbar sind
        kand.sort(key=lambda f: not f["email"])
        for f in kand[:2]:
            betreff, text = mail_bauen(t, f, base)
            db.execute("INSERT INTO anfragen (ticket_id, firma_id, betreff, text) VALUES (?,?,?,?)",
                       (ticket_id, f["id"], betreff, text))
        if len(kand) < 2:
            hinweise.append(f"Nur {len(kand)} weitere Firma(en) für {gew} vorhanden, zwei sind vorgesehen.")

    hinweis = " ".join(hinweise)
    db.execute("UPDATE tickets SET hinweis=? WHERE id=?", (hinweis, ticket_id))
    return hinweis


def ticket_anlegen(db, c, base, erstellt=None):
    gew = gewerk_ermitteln(c["kategorie"], c.get("gewerk"))
    cur = db.execute(
        """INSERT INTO tickets (token, erstellt, adresse, top, name, telefon, sprache, kategorie,
           gewerk, bezirk, art, dringlichkeit, befund, geraet, fehlercode, pruefpunkte, fotos,
           bereits_geloest, zusammenfassung, pruefen, quelle)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (secrets.token_urlsafe(12), erstellt or jetzt(), c["adresse"], c["top"], c["name"],
         c["telefon"], c["sprache"], c["kategorie"], gew, c["bezirk"], c["art"], c["dringlichkeit"],
         c["befund"], c["geraet"], c["fehlercode"], json.dumps(c["pruefpunkte"], ensure_ascii=False),
         json.dumps(c["fotos"], ensure_ascii=False), 1 if c["bereits_geloest"] else 0,
         c["zusammenfassung"], c.get("pruefen", ""), c.get("quelle", "")))
    tid = cur.lastrowid
    zuordnen(db, tid, base, c.get("match_token") or "", c.get("contractor_id"))
    return tid


# ---------------------------------------------------------------- Beispieldaten

def beispieldaten(db):
    if db.execute("SELECT COUNT(*) FROM firmen").fetchone()[0] or \
       db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]:
        return
    # Stammhandwerker über mehrere Bezirke, ein Teil mit Notdienst.
    # Im 10. Bezirk liegt Rohrfix (ohne Notdienst) vor Kovacs (mit Notdienst):
    # ein Notfall nimmt Kovacs, eine normale Kleinreparatur Rohrfix.
    firmen = [
        ("Haustechnik Berger GmbH", "Sanitär", "+43 1 715 11 20", "office@berger-haustechnik.example", "1020, 1030, 1040", 1, 1),
        ("Elektro Novak e.U.", "Elektro", "+43 1 715 22 30", "service@novak-elektro.example", "1020, 1030, 1100", 1, 1),
        ("Installationen Gruber KG", "Sanitär", "+43 1 715 33 40", "angebote@gruber-installationen.example", "1020, 1030, 1110", 0, 0),
        ("Wärme und Wasser Hofer", "Heizung", "+43 1 715 44 50", "anfrage@hofer-waerme.example", "alle", 1, 0),
        ("Elektrotechnik Maier GmbH", "Elektro", "+43 1 715 55 60", "kontakt@maier-elektrotechnik.example", "1030, 1100, 1110", 0, 0),
        ("Tischlerei Leitner GmbH", "Tischler", "+43 1 715 66 70", "office@tischlerei-leitner.example", "1010, 1040, 1060, 1070, 1100", 1, 1),
        ("Glaserei Sommer", "Glaser", "+43 1 715 77 80", "werkstatt@glaserei-sommer.example", "1050, 1060, 1070, 1100", 1, 1),
        ("Rohrfix Zehn GmbH", "Sanitär", "+43 1 715 99 01", "buero@rohrfix-zehn.example", "1100", 0, 1),
        ("Sanitär Kovacs GmbH", "Sanitär", "+43 1 715 88 90", "notdienst@sanitaer-kovacs.example", "1100, 1110, 1120", 1, 1),
    ]
    db.executemany("INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm) VALUES (?,?,?,?,?,?,?)", firmen)

    def zeit(minuten_zurueck):
        n = datetime.now(TZ) if TZ else datetime.now()
        return (n - timedelta(minutes=minuten_zurueck)).strftime("%Y-%m-%d %H:%M:%S")

    tickets = [
        (dict(adresse="Musterstraße 12, 1020 Wien", top="7", name="Marta Kowalska", telefon="+43 660 5550101",
              sprache="Polnisch", kategorie="Wasserschaden", art="notfall", dringlichkeit="Notfall",
              befund="Rohr unter der Küchenspüle gebrochen, Wasser läuft in den Unterschrank. Absperrhahn wurde nicht gefunden.",
              geraet="", fehlercode="", bereits_geloest=False,
              zusammenfassung="Rohrbruch unter der Küchenspüle, aktiver Wasseraustritt.",
              pruefpunkte=[{"punkt": "Absperrhahn gefunden", "status": "nicht erkennbar"},
                           {"punkt": "Wasser läuft weiterhin", "status": "auffällig"},
                           {"punkt": "Steckdosen in der Nähe nass", "status": "in Ordnung"}],
              fotos=["/static/beispiel-1.svg"], gewerk="", bezirk=""), 35),
        (dict(adresse="Beispielgasse 3, 1030 Wien", top="12", name="Jonas Huber", telefon="+43 660 5550102",
              sprache="Deutsch", kategorie="Elektrik", art="kleinreparatur", dringlichkeit="normal",
              befund="Steckdose im Wohnzimmer führt keinen Strom. Sicherung ist eingeschaltet.",
              geraet="Steckdose Wohnzimmer", fehlercode="", bereits_geloest=False,
              zusammenfassung="Einzelne Steckdose ohne Strom, Sicherungen unauffällig.",
              pruefpunkte=[{"punkt": "Sicherung eingeschaltet", "status": "in Ordnung"},
                           {"punkt": "FI-Schalter ausgelöst", "status": "in Ordnung"},
                           {"punkt": "Steckdose verfärbt oder verschmort", "status": "nicht erkennbar"}],
              fotos=["/static/beispiel-2.svg"], gewerk="", bezirk=""), 190),
        (dict(adresse="Beispielgasse 3, 1030 Wien", top="4", name="Ayse Demir", telefon="+43 660 5550103",
              sprache="Türkisch", kategorie="Heizung und Therme", art="groessere_arbeit", dringlichkeit="normal",
              befund="Gastherme meldet seit Wochen wiederholt Fehler, Warmwasser fällt aus. Gerät ist laut Mieterin etwa 18 Jahre alt, Austausch wahrscheinlich.",
              geraet="Gastherme, Typ unbekannt", fehlercode="F28", bereits_geloest=False,
              zusammenfassung="Alte Gastherme mit Fehlercode F28, Austausch oder größere Reparatur prüfen.",
              pruefpunkte=[{"punkt": "Wasserdruck der Heizung", "status": "in Ordnung"},
                           {"punkt": "Gasgeruch", "status": "in Ordnung"},
                           {"punkt": "Typenschild lesbar", "status": "nicht erkennbar"}],
              fotos=["/static/beispiel-3.svg"], gewerk="", bezirk=""), 1500),
    ]
    for c, minuten in tickets:
        ticket_anlegen(db, c, DEFAULT_BASE, erstellt=zeit(minuten))


# ---------------------------------------------------------------- HTML-Bausteine

def badge(text, cls=""):
    return f'<span class="badge {cls}">{esc(text)}</span>'


def dring_badge(d):
    return badge(d, {"Notfall": "b-notfall", "dringend": "b-dringend"}.get(d, "b-normal"))


def status_badge(s):
    return badge(s, {"neu": "b-neu", "erledigt": "b-ok"}.get(s, "b-info"))


def pruef_badge(s):
    return badge(s, {"in Ordnung": "b-ok", "auffällig": "b-dringend"}.get(s, "b-normal"))


def layout(h, titel, inhalt, aktiv=""):
    msg = h.query.get("msg", [""])[0]
    flash = f'<div class="hinweis">{esc(msg)}</div>' if msg else ""
    def nav(href, text, key):
        return f'<a href="{href}"{" class=aktiv" if aktiv == key else ""}>{text}</a>'
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titel)} | Hausverwaltung</title>
<link rel="stylesheet" href="/static/style.css"></head>
<body>
<header class="kopf"><div class="breit">
<a class="marke" href="/">Hausverwaltung</a>
<nav>{nav("/", "Tickets", "tickets")}{nav("/gespraech", "Gespräch übernehmen", "gespraech")}{nav("/firmen", "Firmen", "firmen")}{nav("/firmen/import", "CSV-Import", "import")}</nav>
</div></header>
<main class="breit">{flash}{inhalt}</main>
</body></html>"""


def tabelle_zeile(label, wert):
    return f"<tr><th>{esc(label)}</th><td>{wert}</td></tr>"


# ---------------------------------------------------------------- Seiten: Tickets

def seite_dashboard(h, db):
    sel = h.query.get("status", [""])[0]
    if sel not in STATI:
        sel = ""
    where, args = ("WHERE t.status=?", (sel,)) if sel else ("", ())
    rows = db.execute(f"""
        SELECT t.*, f.name AS firma_name,
          (SELECT COUNT(*) FROM anfragen a WHERE a.ticket_id=t.id AND a.freigegeben=0) AS offen
        FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id {where}
        ORDER BY (CASE WHEN t.status!='erledigt' AND (t.art='notfall' OR t.dringlichkeit='Notfall') THEN 0 ELSE 1 END),
                 (t.status='erledigt'), t.erstellt DESC, t.id DESC""", args).fetchall()
    zaehler = {r["status"]: r["n"] for r in db.execute("SELECT status, COUNT(*) n FROM tickets GROUP BY status")}
    gesamt = sum(zaehler.values())
    ohne_firma = db.execute("""SELECT COUNT(*) FROM tickets WHERE status!='erledigt' AND firma_id IS NULL
        AND (art='notfall' OR dringlichkeit='Notfall')""").fetchone()[0]

    filter_html = [f'<a class="filter{" aktiv" if not sel else ""}" href="/">Alle ({gesamt})</a>']
    for s in STATI:
        filter_html.append(
            f'<a class="filter{" aktiv" if sel == s else ""}" href="/?status={urllib.parse.quote(s)}">'
            f'{esc(s)} ({zaehler.get(s, 0)})</a>')
    warn = ""
    if ohne_firma:
        warn = (f'<div class="warnung"><strong>{ohne_firma} offene(r) Notfall ohne zugewiesene Firma.</strong> '
                f'Bitte sofort manuell zuweisen.</div>')

    zeilen = []
    for r in rows:
        hin = []
        if r["status"] != "erledigt":
            if r["bereits_geloest"]:
                hin.append("Als bereits gelöst gemeldet, bitte prüfen")
            if r["pruefen"]:
                hin.append("Bitte prüfen: " + r["pruefen"])
            if r["firma_id"] is None:
                hin.append("Keine Firma zugewiesen")
            if r["offen"]:
                hin.append(f"{r['offen']} Anfrage(n) warten auf Freigabe")
        cls = "notfall" if (r["status"] != "erledigt" and ist_notfall(r)) else ""
        zeilen.append(f"""<tr class="{cls}">
<td><a href="/ticket/{r['id']}">#{r['id']}</a></td>
<td>{esc(zeit_anzeige(r['erstellt']))}</td>
<td>{dring_badge(r['dringlichkeit'])}</td>
<td>{esc(r['adresse'])}{(', Top ' + esc(r['top'])) if r['top'] else ''}</td>
<td>{esc(r['kategorie'])}<br><span class="klein">{esc(ARTEN.get(r['art'], r['art']))}</span></td>
<td>{esc(r['firma_name']) if r['firma_name'] else '<span class="klein">keine</span>'}</td>
<td>{status_badge(r['status'])}</td>
<td class="klein">{esc('; '.join(hin))}</td></tr>""")
    if not zeilen:
        zeilen.append('<tr><td colspan="8" class="leer">Keine Tickets in dieser Ansicht.</td></tr>')
    body = f"""<h1>Tickets</h1>{warn}
<div class="filterleiste">{''.join(filter_html)}</div>
<table class="liste"><thead><tr><th>Nr.</th><th>Erstellt</th><th>Dringlichkeit</th><th>Adresse</th>
<th>Kategorie und Art</th><th>Firma</th><th>Status</th><th>Hinweis</th></tr></thead>
<tbody>{''.join(zeilen)}</tbody></table>"""
    h.html(layout(h, "Tickets", body, "tickets"))


def seite_ticket(h, db, tid):
    t = db.execute("SELECT t.*, f.name AS firma_name, f.telefon AS firma_tel, f.email AS firma_mail "
                   "FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id WHERE t.id=?", (tid,)).fetchone()
    if not t:
        return h.nicht_gefunden()
    punkte = json.loads(t["pruefpunkte"])
    fotos = json.loads(t["fotos"])
    firmen = db.execute("SELECT * FROM firmen ORDER BY name").fetchall()
    anfragen = db.execute("SELECT a.*, f.name AS fname, f.email AS femail FROM anfragen a "
                          "JOIN firmen f ON f.id=a.firma_id WHERE ticket_id=? ORDER BY a.id", (tid,)).fetchall()
    base = h.base()
    link = f"{base}/status/{t['token']}"

    stamm = [
        tabelle_zeile("Erstellt", esc(zeit_anzeige(t["erstellt"]))),
        tabelle_zeile("Adresse", esc(t["adresse"])),
        tabelle_zeile("Top", esc(t["top"]) or "&nbsp;"),
        tabelle_zeile("Mieter", esc(t["name"])),
        tabelle_zeile("Telefon", esc(t["telefon"])),
        tabelle_zeile("Sprache", esc(t["sprache"])),
        tabelle_zeile("Kategorie", esc(t["kategorie"])),
        tabelle_zeile("Gewerk (erkannt)", esc(t["gewerk"]) or "nicht erkannt"),
        tabelle_zeile("Bezirk (Angabe)", esc(t["bezirk"]) or "aus Adresse abgeleitet"),
        tabelle_zeile("Gerät", esc(t["geraet"])),
        tabelle_zeile("Fehlercode", esc(t["fehlercode"])),
        tabelle_zeile("Bereits gelöst", "ja" if t["bereits_geloest"] else "nein"),
    ]
    pp = "".join(
        f"<tr><td>{esc(p['punkt'])}</td><td>{pruef_badge(p['status'])}</td><td>"
        + (f'<a href="{esc(p["foto"])}" target="_blank" rel="noopener noreferrer">Foto</a>' if p.get("foto") else "")
        + "</td></tr>" for p in punkte) \
        or '<tr><td colspan="3" class="leer">Keine Prüfpunkte erfasst.</td></tr>'
    fo = "".join(
        f'<a class="foto" href="{esc(u)}" target="_blank" rel="noopener noreferrer">'
        f'<img src="{esc(u)}" alt="Foto {i + 1} zum Ticket" loading="lazy"></a>'
        for i, u in enumerate(fotos)) or '<p class="klein">Keine Fotos.</p>'

    if t["firma_id"]:
        marke = badge("informiert", "b-ok") if t["informiert"] else ""
        firma_block = (f"<p><strong>{esc(t['firma_name'])}</strong> {marke}"
                       f"<br>Telefon {esc(t['firma_tel']) or 'nicht hinterlegt'}"
                       f"<br>E-Mail {esc(t['firma_mail']) or 'nicht hinterlegt'}</p>")
    else:
        firma_block = '<p class="klein">Noch keine Firma zugewiesen.</p>'
    hinweis_block = f'<div class="warnung">{esc(t["hinweis"])}</div>' if t["hinweis"] else ""
    if t["pruefen"]:
        hinweis_block = (
            f'<div class="warnung"><strong>Bitte prüfen:</strong> {esc(t["pruefen"])}. '
            f'Diese Angaben hat das Sprachmodell nicht sicher aus dem Gespräch erkannt.'
            f'<form method="post" action="/ticket/{tid}/geprueft" class="inline"> '
            f'<button>Als geprüft markieren</button></form></div>') + hinweis_block
    opts = '<option value="">keine Firma</option>' + "".join(
        f'<option value="{f["id"]}"{" selected" if f["id"] == t["firma_id"] else ""}>'
        f'{esc(f["name"])} ({esc(f["gewerk"])}{", Stamm" if f["stamm"] else ""})</option>' for f in firmen)

    anfr_html = ""
    if t["art"] == "groessere_arbeit":
        teile = []
        for a in anfragen:
            if a["freigegeben"]:
                kopf = (f'<p>{badge("Als versendet markiert", "b-ok")} am {esc(zeit_anzeige(a["freigegeben_am"]))}. '
                        f'<span class="klein">Es wurde keine E-Mail tatsächlich verschickt.</span></p>')
                aktion = ""
            else:
                kopf = f'<p>{badge("Entwurf, wartet auf Freigabe", "b-dringend")}</p>'
                fopts = "".join(
                    f'<option value="{f["id"]}"{" selected" if f["id"] == a["firma_id"] else ""}>{esc(f["name"])}'
                    f' ({esc(f["gewerk"])})</option>' for f in firmen)
                if a["femail"]:
                    frei = (f'<form method="post" action="/anfrage/{a["id"]}/freigeben" class="inline">'
                            f'<button class="primaer">Freigeben</button></form>')
                else:
                    frei = '<span class="klein">Freigabe nicht möglich: keine E-Mail-Adresse bei dieser Firma.</span>'
                aktion = (f'<div class="aktionen">{frei}'
                          f'<form method="post" action="/anfrage/{a["id"]}/empfaenger" class="inline">'
                          f'<select name="firma_id">{fopts}</select> <button>Empfänger ändern</button></form></div>')
            teile.append(f"""<div class="karte">
<p><strong>An:</strong> {esc(a['fname'])} &lt;{esc(a['femail']) or 'keine E-Mail'}&gt;<br>
<strong>Betreff:</strong> {esc(a['betreff'])}</p>{kopf}
<pre class="mail">{esc(a['text'])}</pre>{aktion}</div>""")
        anfr_html = "<h2>Anfrage-Mails</h2>" + ("".join(teile) or
            '<p class="klein">Keine Entwürfe vorhanden. Es wurden keine passenden weiteren Firmen gefunden.</p>')

    status_opts = "".join(f'<option{" selected" if s == t["status"] else ""}>{esc(s)}</option>' for s in STATI)
    erledigt_btn = "" if t["status"] == "erledigt" else (
        f'<form method="post" action="/ticket/{tid}/status" class="inline">'
        f'<input type="hidden" name="status" value="erledigt"><button class="primaer">Als erledigt markieren</button></form>')

    body = f"""<p class="zurueck"><a href="/">Zurück zur Ticketliste</a></p>
<h1>Ticket #{t['id']} {dring_badge(t['dringlichkeit'])} {status_badge(t['status'])}</h1>
<p class="klein">Art: {esc(ARTEN.get(t['art'], t['art']))}{(' | Quelle: ' + esc(t['quelle'])) if t['quelle'] else ''}</p>
{hinweis_block}
<div class="zwei">
<section><h2>Meldung</h2>
<p class="zusammenfassung">{esc(t['zusammenfassung']) or 'Keine Zusammenfassung.'}</p>
<h3>Befund</h3><p>{esc(t['befund']) or 'Kein Befund erfasst.'}</p>
<table class="daten">{''.join(stamm)}</table></section>
<section><h2>Firma</h2>{firma_block}
<form method="post" action="/ticket/{tid}/firma" class="reihe"><select name="firma_id">{opts}</select>
<button>Firma setzen</button></form>
<form method="post" action="/ticket/{tid}/zuordnen" class="reihe">
<button>Automatisch neu zuordnen</button>
<span class="klein">Verwirft nicht freigegebene Entwürfe und rechnet neu.</span></form>
<h2>Status</h2>
<div class="aktionen">{erledigt_btn}
<form method="post" action="/ticket/{tid}/status" class="inline"><select name="status">{status_opts}</select>
<button>Status setzen</button></form></div>
<h2>Link für den Mieter</h2>
<p><a href="/status/{esc(t['token'])}" target="_blank">{esc(link)}</a></p>
<p class="klein">Diese Seite zeigt nur Status und Zusammenfassung, keine Firmenkontakte.</p></section>
</div>
<h2>Prüfpunkte</h2>
<table class="liste schmal"><thead><tr><th>Punkt</th><th>Status</th><th>Foto</th></tr></thead><tbody>{pp}</tbody></table>
<h2>Fotos</h2><div class="fotos">{fo}</div>
{anfr_html}"""
    h.html(layout(h, f"Ticket #{tid}", body, "tickets"))


def post_ticket_status(h, db, tid):
    f = h.form()
    s = f.get("status", "")
    if s not in STATI or not db.execute("SELECT 1 FROM tickets WHERE id=?", (tid,)).fetchone():
        return h.nicht_gefunden()
    with db:
        db.execute("UPDATE tickets SET status=? WHERE id=?", (s, tid))
    h.redirect(f"/ticket/{tid}", f"Status gesetzt: {s}")


def post_ticket_firma(h, db, tid):
    f = h.form()
    fid = f.get("firma_id", "")
    if not db.execute("SELECT 1 FROM tickets WHERE id=?", (tid,)).fetchone():
        return h.nicht_gefunden()
    with db:
        if fid:
            if not db.execute("SELECT 1 FROM firmen WHERE id=?", (fid,)).fetchone():
                return h.nicht_gefunden()
            db.execute("UPDATE tickets SET firma_id=?, informiert=0 WHERE id=?", (fid, tid))
        else:
            db.execute("UPDATE tickets SET firma_id=NULL, informiert=0 WHERE id=?", (tid,))
    h.redirect(f"/ticket/{tid}", "Firma gespeichert. Der Status wurde nicht verändert.")


def post_ticket_zuordnen(h, db, tid):
    if not db.execute("SELECT 1 FROM tickets WHERE id=?", (tid,)).fetchone():
        return h.nicht_gefunden()
    with db:
        hin = zuordnen(db, tid, h.base())
    h.redirect(f"/ticket/{tid}", "Neu zugeordnet." + (" " + hin if hin else ""))


def post_anfrage_freigeben(h, db, aid):
    a = db.execute("SELECT a.*, f.email FROM anfragen a JOIN firmen f ON f.id=a.firma_id WHERE a.id=?", (aid,)).fetchone()
    if not a:
        return h.nicht_gefunden()
    if a["freigegeben"]:
        return h.redirect(f"/ticket/{a['ticket_id']}", "Bereits freigegeben.")
    if not a["email"]:
        return h.redirect(f"/ticket/{a['ticket_id']}", "Freigabe nicht möglich: Firma hat keine E-Mail-Adresse.")
    with db:
        db.execute("UPDATE anfragen SET freigegeben=1, freigegeben_am=? WHERE id=?", (jetzt(), aid))
        db.execute("UPDATE tickets SET status='Angebote angefragt' WHERE id=? AND status='neu'", (a["ticket_id"],))
    h.redirect(f"/ticket/{a['ticket_id']}", "Als versendet markiert. Es wurde keine E-Mail tatsächlich gesendet.")


def post_anfrage_empfaenger(h, db, aid):
    a = db.execute("SELECT * FROM anfragen WHERE id=?", (aid,)).fetchone()
    f = db.execute("SELECT * FROM firmen WHERE id=?", (h.form().get("firma_id", ""),)).fetchone()
    if not a or not f:
        return h.nicht_gefunden()
    if a["freigegeben"]:
        return h.redirect(f"/ticket/{a['ticket_id']}", "Freigegebene Anfragen lassen sich nicht ändern.")
    t = db.execute("SELECT * FROM tickets WHERE id=?", (a["ticket_id"],)).fetchone()
    betreff, text = mail_bauen(t, f, h.base())
    with db:
        db.execute("UPDATE anfragen SET firma_id=?, betreff=?, text=? WHERE id=?", (f["id"], betreff, text, aid))
    h.redirect(f"/ticket/{a['ticket_id']}", "Empfänger geändert, Mail neu erzeugt.")


def seite_mieter(h, db, token):
    t = db.execute("SELECT t.*, f.name AS firma_name FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id "
                   "WHERE t.token=?", (token,)).fetchone()
    if not t:
        return h.nicht_gefunden()
    text = {
        "neu": "Ihre Meldung ist bei uns eingegangen und wird bearbeitet.",
        "Firma beauftragt": "Wir haben eine Handwerksfirma mit Ihrem Anliegen beauftragt."
                            + (f" Beauftragte Firma: {t['firma_name']}." if t["firma_name"] else ""),
        "Angebote angefragt": "Für die notwendigen Arbeiten holen wir derzeit Angebote ein.",
        "erledigt": "Ihr Anliegen ist als erledigt markiert.",
    }[t["status"]]
    schritte = ["neu", "Firma beauftragt", "Angebote angefragt", "erledigt"]
    labels = {"neu": "Eingegangen", "Firma beauftragt": "Firma beauftragt",
              "Angebote angefragt": "Angebote angefragt", "erledigt": "Erledigt"}
    li = "".join(f'<li class="{"aktuell" if s == t["status"] else ""}">{labels[s]}</li>' for s in schritte)
    notruf = ""
    if ist_notfall(t) and t["status"] != "erledigt":
        notruf = '<p class="warnung">Bei akuter Gefahr für Personen wählen Sie bitte sofort den Notruf 112.</p>'
    body = f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Status Ihrer Meldung</title><link rel="stylesheet" href="/static/style.css"></head>
<body class="mieter"><main class="schmal-seite">
<h1>Status Ihrer Meldung</h1>
<p class="klein">Meldung Nr. {t['id']} vom {esc(zeit_anzeige(t['erstellt']))}<br>
{esc(t['adresse'])}{(', Top ' + esc(t['top'])) if t['top'] else ''}</p>
<p class="aktuell-status">{status_badge(t['status'])}</p>
<p>{esc(text)}</p>{notruf}
<ol class="schritte">{li}</ol>
<h2>Ihre Meldung</h2>
<p><strong>Kategorie:</strong> {esc(t['kategorie']) or 'nicht angegeben'}</p>
<p>{esc(t['zusammenfassung']) or 'Keine Zusammenfassung.'}</p>
<p class="klein">Bei Rückfragen wenden Sie sich bitte an Ihre Hausverwaltung und nennen Sie die Meldungsnummer.</p>
</main></body></html>"""
    h.html(body)


# ---------------------------------------------------------------- Seiten: Firmen

def firma_formular(f, fehler="", aktion="/firmen/neu", titel="Neue Firma"):
    f = f or {}
    gew = "".join(f'<option value="{esc(g)}">' for g in GEWERKE)
    def v(k): return esc(f[k]) if k in f.keys() and f[k] is not None else ""
    def chk(k): return " checked" if (k in f.keys() and f[k]) else ""
    err = f'<div class="warnung">{esc(fehler)}</div>' if fehler else ""
    return f"""<p class="zurueck"><a href="/firmen">Zurück zur Firmenliste</a></p>
<h1>{esc(titel)}</h1>{err}
<form method="post" action="{aktion}" class="formular">
<label>Name<input name="name" value="{v('name')}" required maxlength="200"></label>
<label>Gewerk<input name="gewerk" value="{v('gewerk')}" list="gewerke" maxlength="100">
<datalist id="gewerke">{gew}</datalist>
<span class="klein">Frei eintragbar. Erkannt werden unter anderem Sanitär, Heizung, Installateur, Elektro, Schlüsseldienst, Maler, Dach, Tischler.</span></label>
<label>Telefon<input name="telefon" value="{v('telefon')}" maxlength="60"></label>
<label>E-Mail<input name="email" type="email" value="{v('email')}" maxlength="200"></label>
<label>Bezirke<input name="bezirke" value="{v('bezirke')}" maxlength="300">
<span class="klein">Bezirksnummern oder PLZ, durch Komma getrennt, z. B. "1020, 1030, 1100" oder "2, 3, 10". "alle" steht für das ganze Stadtgebiet.</span></label>
<label class="check"><input type="checkbox" name="notdienst" value="1"{chk('notdienst')}> Notdienst (auch außerhalb der Geschäftszeiten erreichbar)</label>
<label class="check"><input type="checkbox" name="stamm" value="1"{chk('stamm')}> Stammhandwerker</label>
<div class="aktionen"><button class="primaer">Speichern</button> <a href="/firmen">Abbrechen</a></div>
</form>"""


def firma_pruefen(f):
    if not f.get("name", "").strip():
        return "Name fehlt."
    if f.get("email") and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"].strip()):
        return "E-Mail-Adresse sieht ungültig aus."
    return ""


def firma_felder(f):
    return (f.get("name", "").strip()[:200], f.get("gewerk", "").strip()[:100], f.get("telefon", "").strip()[:60],
            f.get("email", "").strip()[:200], f.get("bezirke", "").strip()[:300],
            1 if f.get("notdienst") else 0, 1 if f.get("stamm") else 0)


def seite_firmen(h, db):
    q = h.query.get("q", [""])[0].strip()
    if q:
        like = f"%{q}%"
        rows = db.execute("SELECT * FROM firmen WHERE name LIKE ? OR gewerk LIKE ? OR bezirke LIKE ? "
                          "ORDER BY stamm DESC, gewerk, name", (like, like, like)).fetchall()
    else:
        rows = db.execute("SELECT * FROM firmen ORDER BY stamm DESC, gewerk, name").fetchall()
    zeilen = []
    for r in rows:
        stamm_btn = (f'<form method="post" action="/firmen/{r["id"]}/stamm" class="inline"><button>'
                     f'{"Stamm entfernen" if r["stamm"] else "Als Stamm markieren"}</button></form>')
        zeilen.append(f"""<tr><td><a href="/firmen/{r['id']}">{esc(r['name'])}</a></td><td>{esc(r['gewerk'])}</td>
<td>{esc(r['telefon'])}</td><td>{esc(r['email'])}</td><td>{esc(r['bezirke'])}</td>
<td>{'ja' if r['notdienst'] else 'nein'}</td><td>{badge('Stamm', 'b-ok') if r['stamm'] else 'nein'}</td>
<td>{stamm_btn}</td></tr>""")
    if not zeilen:
        zeilen.append('<tr><td colspan="8" class="leer">Keine Firmen gefunden.</td></tr>')
    body = f"""<h1>Firmen</h1>
<div class="aktionen"><a class="knopf primaer" href="/firmen/neu">Neue Firma</a>
<a class="knopf" href="/firmen/import">CSV importieren</a>
<form method="get" action="/firmen" class="inline"><input name="q" value="{esc(q)}" placeholder="Suche"> <button>Suchen</button></form></div>
<table class="liste"><thead><tr><th>Name</th><th>Gewerk</th><th>Telefon</th><th>E-Mail</th><th>Bezirke</th>
<th>Notdienst</th><th>Stamm</th><th></th></tr></thead><tbody>{''.join(zeilen)}</tbody></table>"""
    h.html(layout(h, "Firmen", body, "firmen"))


def seite_firma_neu(h, db):
    h.html(layout(h, "Neue Firma", firma_formular(None), "firmen"))


def post_firma_neu(h, db):
    f = h.form()
    fehler = firma_pruefen(f)
    if fehler:
        return h.html(layout(h, "Neue Firma", firma_formular(f, fehler), "firmen"), 422)
    with db:
        db.execute("INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm) VALUES (?,?,?,?,?,?,?)",
                   firma_felder(f))
    h.redirect("/firmen", "Firma angelegt.")


def seite_firma_bearbeiten(h, db, fid):
    r = db.execute("SELECT * FROM firmen WHERE id=?", (fid,)).fetchone()
    if not r:
        return h.nicht_gefunden()
    h.html(layout(h, r["name"], firma_formular(r, "", f"/firmen/{fid}", "Firma bearbeiten"), "firmen"))


def post_firma_bearbeiten(h, db, fid):
    if not db.execute("SELECT 1 FROM firmen WHERE id=?", (fid,)).fetchone():
        return h.nicht_gefunden()
    f = h.form()
    fehler = firma_pruefen(f)
    if fehler:
        return h.html(layout(h, "Firma bearbeiten", firma_formular(f, fehler, f"/firmen/{fid}", "Firma bearbeiten"), "firmen"), 422)
    with db:
        db.execute("UPDATE firmen SET name=?, gewerk=?, telefon=?, email=?, bezirke=?, notdienst=?, stamm=? WHERE id=?",
                   firma_felder(f) + (fid,))
    h.redirect("/firmen", "Firma gespeichert.")


def post_firma_stamm(h, db, fid):
    with db:
        n = db.execute("UPDATE firmen SET stamm = 1 - stamm WHERE id=?", (fid,)).rowcount
    if not n:
        return h.nicht_gefunden()
    h.redirect("/firmen", "Stammhandwerker-Markierung geändert.")


# ---------------------------------------------------------------- CSV-Import (Apify Google Maps Scraper)

SPALTEN = {
    "name": ["title", "name", "firmenname", "firma"],
    "gewerk": ["categoryname", "category", "categories/0", "categories.0", "kategorie", "gewerk"],
    "telefon": ["phone", "phoneunformatted", "telefon", "phones/0", "phones.0"],
    "plz": ["postalcode", "postal code", "plz", "zip", "bezirke"],
    "adresse": ["address", "adresse", "street"],
}
EMAIL_RX = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def csv_lesen(daten):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = daten.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = daten.decode("latin-1")
    kopf = text.split("\n", 1)[0]
    trenner = max([",", ";", "\t"], key=lambda c: kopf.count(c))
    return list(csv.DictReader(io.StringIO(text), delimiter=trenner))


def csv_importieren(db, zeilen):
    stat = {"neu": 0, "doppelt": 0, "ohne_name": 0, "geschlossen": 0, "ohne_email": 0}
    vorhanden = {(schluessel(f["name"]), re.sub(r"\D", "", f["telefon"]))
                 for f in db.execute("SELECT name, telefon FROM firmen")}
    for roh in zeilen[:5000]:
        z = {(k or "").strip().lower(): (v or "").strip() for k, v in roh.items() if k}
        def erste(key):
            for c in SPALTEN[key]:
                if z.get(c):
                    return z[c]
            return ""
        if z.get("permanentlyclosed", "").lower() == "true" or z.get("temporarilyclosed", "").lower() == "true":
            stat["geschlossen"] += 1
            continue
        name = erste("name")
        if not name:
            stat["ohne_name"] += 1
            continue
        telefon = erste("telefon")
        email = ""
        for k, v in z.items():
            if k.startswith("email") and v:
                m = EMAIL_RX.search(v)
                if m:
                    email = m.group(0)
                    break
        plz = erste("plz")
        if not plz:
            m = re.search(r"\b(\d{4})\b", erste("adresse"))
            plz = m.group(1) if m else ""
        kat = erste("gewerk")
        gewerk = gewerk_von(kat) or kat
        key = (schluessel(name), re.sub(r"\D", "", telefon))
        if key in vorhanden:
            stat["doppelt"] += 1
            continue
        vorhanden.add(key)
        if not email:
            stat["ohne_email"] += 1
        db.execute("INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm) VALUES (?,?,?,?,?,0,0)",
                   (name[:200], gewerk[:100], telefon[:60], email[:200], plz[:300]))
        stat["neu"] += 1
    return stat


def seite_import(h, db, ergebnis=None, fehler=""):
    res = ""
    if fehler:
        res = f'<div class="warnung">{esc(fehler)}</div>'
    if ergebnis:
        res = f"""<div class="karte"><h2>Ergebnis</h2><ul>
<li>Neu angelegt: <strong>{ergebnis['neu']}</strong></li>
<li>Als Doppelte übersprungen (gleicher Name und gleiche Telefonnummer): {ergebnis['doppelt']}</li>
<li>Als geschlossen markiert und übersprungen: {ergebnis['geschlossen']}</li>
<li>Ohne Namen übersprungen: {ergebnis['ohne_name']}</li>
<li>Davon ohne E-Mail-Adresse angelegt: {ergebnis['ohne_email']}</li></ul>
<p><a href="/firmen">Zur Firmenliste</a></p></div>"""
    body = f"""<h1>Firmen per CSV importieren</h1>{res}
<form method="post" action="/firmen/import" enctype="multipart/form-data" class="formular">
<label>CSV-Datei vom Apify Google Maps Scraper<input type="file" name="datei" accept=".csv,text/csv" required></label>
<div class="aktionen"><button class="primaer">Importieren</button></div></form>
<h2>Was beim Import passiert</h2>
<ul class="text">
<li>Gelesen werden die Spalten <code>title</code> (Name), <code>categoryName</code> (Gewerk), <code>phone</code>, <code>postalCode</code>
und, falls vorhanden, <code>email</code> oder <code>emails/0</code>. Trennzeichen Komma, Semikolon oder Tabulator werden erkannt.</li>
<li>Der Scraper liefert E-Mail-Adressen nur, wenn die Kontaktanreicherung aktiv war. Firmen ohne E-Mail werden trotzdem angelegt, aber Anfrage-Mails an sie lassen sich nicht freigeben.</li>
<li>Importierte Firmen sind immer <strong>kein Stammhandwerker</strong> und <strong>ohne Notdienst</strong>. Das gibt der Scraper nicht her. Bitte danach in der Firmenliste prüfen.</li>
<li>Als Bezirk wird die PLZ des Firmenstandorts eingetragen. Das ist der Sitz, nicht das Einsatzgebiet. Bitte bei Bedarf anpassen.</li>
<li>Das Gewerk wird aus der Google-Kategorie abgeleitet (z. B. "Installateur" wird zu "Sanitär"). Unbekannte Kategorien bleiben im Originaltext stehen und werden bei der automatischen Zuordnung nicht berücksichtigt.</li>
</ul>"""
    h.html(layout(h, "CSV-Import", body, "import"))


def post_import(h, db):
    ctype = h.headers.get("Content-Type", "")
    if "multipart/form-data" not in ctype:
        return seite_import(h, db, fehler="Keine Datei übermittelt.")
    raw = h.body(8 * 1024 * 1024)
    msg = BytesParser(policy=email_policy).parsebytes(
        b"Content-Type: " + ctype.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw)
    daten = None
    for part in msg.iter_parts():
        if part.get_param("name", header="content-disposition") == "datei":
            daten = part.get_payload(decode=True)
    if not daten:
        return seite_import(h, db, fehler="Die Datei ist leer oder fehlt.")
    try:
        zeilen = csv_lesen(daten)
    except csv.Error as e:
        return seite_import(h, db, fehler=f"CSV konnte nicht gelesen werden: {e}")
    if not zeilen:
        return seite_import(h, db, fehler="Die CSV enthält keine Datenzeilen.")
    with db:
        stat = csv_importieren(db, zeilen)
    seite_import(h, db, ergebnis=stat)


# ---------------------------------------------------------------- API

def api_schluessel_ok(h):
    """Leerer Schlüssel: lokal offen, auf der veröffentlichten App geschlossen."""
    if not API_KEY:
        return not os.environ.get("CURSOR_APP_ID", "").strip()
    gesendet = h.headers.get("X-API-Key", "")
    if not gesendet:
        auth = h.headers.get("Authorization", "")
        gesendet = auth[7:] if auth.lower().startswith("bearer ") else ""
    return hmac.compare_digest(gesendet, API_KEY)


def api_json_body(h):
    if not api_schluessel_ok(h):
        return None, [{"fehler": "auth"}]
    laenge = int(h.headers.get("Content-Length") or 0)
    if laenge > 1024 * 1024:
        return None, ["zu_gross"]
    try:
        return json.loads(h.body(1024 * 1024).decode("utf-8")), None
    except Exception:
        return None, ["kein_json"]


def api_auth_antwort(h, marker):
    if marker == [{"fehler": "auth"}]:
        return h.json({"fehler": ["API-Schlüssel fehlt oder falsch (Header X-API-Key oder Authorization: Bearer)."]}, 401)
    if marker == ["zu_gross"]:
        return h.json({"fehler": ["Body zu groß (max. 1 MB)."]}, 413)
    if marker == ["kein_json"]:
        return h.json({"fehler": ["Body ist kein gültiges JSON."]}, 400)
    return None


def find_contractor(db, d):
    """Stammhandwerker für den laufenden Anruf. Erfindet nie eine Firma."""
    fehler = []
    if not isinstance(d, dict):
        return None, ["Der Body muss ein JSON-Objekt sein."]
    adresse = _s(d.get("adresse"), 300)
    kategorie = _s(d.get("kategorie"), 200)
    if not adresse:
        fehler.append("adresse fehlt.")
    if not kategorie:
        fehler.append("kategorie fehlt.")
    if d.get("dringlichkeit") in (None, ""):
        fehler.append("dringlichkeit fehlt.")
        dring = None
    else:
        dring = dringlichkeit_von(d.get("dringlichkeit"))
        if not dring:
            fehler.append("dringlichkeit ungültig (erlaubt: Notfall, dringend, normal).")
    art = art_von(d.get("art"))
    if not art:
        fehler.append("art fehlt oder ist ungültig (erlaubt: kleinreparatur, notfall, groessere_arbeit).")
    if fehler:
        return None, fehler
    gew = gewerk_ermitteln(kategorie, _s(d.get("gewerk"), 100))
    tokens = ticket_bezirk(adresse, _s(d.get("bezirk"), 100))
    bezirk_text = ", ".join(sorted(tokens, key=int)) if tokens else ""
    if not gew:
        return {"found": False, "gefunden": False, "firma": None, "gewerk": None, "bezirk": bezirk_text,
                "rueckmeldung": None, "satz": KEIN_GEWERK, "hinweis": KEIN_GEWERK}, []
    firmen = db.execute("SELECT * FROM firmen ORDER BY id").fetchall()
    einsatz = art_effektiv(art, dring)
    gewaehlt, hinweise, _ = waehle_stamm(firmen, gew, tokens, einsatz == "notfall")
    if not gewaehlt:
        grund = " ".join(hinweise) if hinweise else KEIN_STAMM
        return {"found": False, "gefunden": False, "firma": None, "gewerk": gew, "bezirk": bezirk_text,
                "rueckmeldung": None, "satz": KEIN_STAMM, "hinweis": grund}, []
    token = secrets.token_urlsafe(18)
    db.execute("INSERT INTO contractor_matches (token, firma_id, erstellt) VALUES (?,?,?)",
               (token, gewaehlt["id"], jetzt()))
    satz = reaktionszeit_satz(dring, gewaehlt["name"])
    hinweis = " ".join(hinweise)
    if einsatz == "groessere_arbeit":
        hinweis = (hinweis + " " if hinweis else "") + (
            "Größere Arbeit: Zusätzlich werden zwei weitere Firmen um ein Angebot gebeten. "
            "Versendet wird erst nach Freigabe durch die Hausverwaltung.")
    return {
        "found": True,
        "gefunden": True,
        "contractor_id": gewaehlt["id"],
        "match_token": token,
        "name": gewaehlt["name"],
        "telefon": gewaehlt["telefon"],
        "notdienst": bool(gewaehlt["notdienst"]),
        "firma": {"name": gewaehlt["name"], "telefon": gewaehlt["telefon"], "notdienst": bool(gewaehlt["notdienst"])},
        "gewerk": gew,
        "bezirk": bezirk_text,
        "reaktionszeit": satz,
        "satz": satz,
        "rueckmeldung": REAKTION[dring],
        "hinweis": hinweis,
    }, []


def ticket_antwort(h, db, tid):
    t = db.execute("SELECT t.*, f.name AS firma_name FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id "
                   "WHERE t.id=?", (tid,)).fetchone()
    n = db.execute("SELECT COUNT(*) FROM anfragen WHERE ticket_id=?", (tid,)).fetchone()[0]
    return {"id": tid, "status": t["status"], "zugewiesene_firma": t["firma_name"],
            "informiert": bool(t["informiert"]), "anfrage_entwuerfe": n, "hinweis": t["hinweis"],
            "statusseite": f"{h.base()}/status/{t['token']}"}


def api_ticket_anlegen(h, db):
    d, marker = api_json_body(h)
    if marker:
        return api_auth_antwort(h, marker)
    c, fehler = validiere_ticket(d)
    if fehler:
        return h.json({"fehler": fehler}, 422)
    with db:
        tid = ticket_anlegen(db, c, h.base())
    h.json(ticket_antwort(h, db, tid), 201)


def api_ticket_aus_transkript(h, db):
    """POST /api/tickets/from-transcript: Body mit dem Transkript, das Sprachmodell fuellt die Felder."""
    # Der Aufruf kostet Guthaben beim Sprachmodell, deshalb nie ganz offen auf einer oeffentlichen App.
    if API_KEY:
        if not api_schluessel_ok(h):
            return api_auth_antwort(h, [{"fehler": "auth"}])
    elif HOST not in LOKALE_HOSTS:
        return h.json({"fehler": ["Dieser Endpunkt ruft ein Sprachmodell auf und braucht deshalb einen "
                                  "gesetzten TICKET_API_KEY."]}, 401)
    if int(h.headers.get("Content-Length") or 0) > 1024 * 1024:
        return api_auth_antwort(h, ["zu_gross"])
    text = transkript_aus_body(h.body(1024 * 1024))
    if not text:
        return h.json({"fehler": ["transkript fehlt oder ist leer."]}, 422)
    try:
        roh = transkript.auslesen(text)
    except transkript.LLMFehler as e:
        return h.json({"fehler": [str(e)]}, e.status)
    d, unsicher = felder_aus_modell(roh, text)
    if not d["adresse"]:
        d["adresse"] = FEHLENDE_ADRESSE
    c, fehler = validiere_ticket(d)
    if fehler:
        return h.json({"fehler": fehler}, 422)
    c["pruefen"] = ", ".join(FELD_LABEL[f] for f in unsicher)
    c["quelle"] = QUELLE_TRANSKRIPT
    with db:
        tid = ticket_anlegen(db, c, h.base())
    antwort = ticket_antwort(h, db, tid)
    antwort["bitte_pruefen"] = unsicher
    h.json(antwort, 201)


def api_find_contractor(h, db):
    d, marker = api_json_body(h)
    if marker:
        return api_auth_antwort(h, marker)
    with db:
        out, fehler = find_contractor(db, d)
    if fehler:
        return h.json({"fehler": fehler}, 422)
    h.json(out, 200)


# ---------------------------------------------------------------- Gespraech uebernehmen (Transkript)

KATEGORIEN = ["Heizung", "Wasser", "Strom", "Fenster/Türen", "Sonstiges"]
FEHLENDE_ADRESSE = "Adresse fehlt, bitte prüfen"
QUELLE_TRANSKRIPT = "Gesprächstranskript"
LOKALE_HOSTS = ("127.0.0.1", "localhost", "::1")
FELD_LABEL = {
    "adresse": "Adresse", "stiege": "Stiege", "top": "Top", "name": "Name", "telefon": "Telefon",
    "sprache": "Sprache", "kategorie": "Kategorie", "dringlichkeit": "Dringlichkeit", "art": "Art",
    "befund": "Befund", "geraet": "Gerät", "fehlercode": "Fehlercode", "bereits_geloest": "Bereits gelöst",
    "zusammenfassung_deutsch": "Zusammenfassung", "pruefpunkte": "Prüfpunkte",
}
OPTIONAL = ("stiege", "top", "geraet", "fehlercode", "pruefpunkte", "sprache", "zusammenfassung_deutsch")
ART_LABEL = {"kleinreparatur": "Kleinreparatur", "groessere_arbeit": "größere Arbeit", "notfall": "Notfall"}


def kategorie_von(v):
    k = schluessel(v)
    for name in KATEGORIEN:
        if schluessel(name) == k:
            return name
    if k.startswith("fenster") or k.startswith("tuer"):
        return "Fenster/Türen"
    return None


def felder_aus_modell(roh, transkript_text=""):
    """Macht aus der Antwort des Sprachmodells ein Ticket-Dict mit exakten deutschen Werten.

    Gibt (felder, unsicher) zurueck. Alles Unklare wird auf einen sicheren Standard gesetzt
    und in der Liste unsicher genannt, nie still geraten.
    """
    roh = roh if isinstance(roh, dict) else {}
    unsicher = []

    def marke(f):
        if f in FELD_LABEL and f not in unsicher:
            unsicher.append(f)

    gemeldet = roh.get("unsicher")
    if isinstance(gemeldet, list):
        for f in gemeldet:
            marke(schluessel(f).replace(" ", "_"))

    d = {}
    for f, n in (("adresse", 300), ("stiege", 30), ("top", 50), ("name", 200), ("telefon", 60),
                 ("sprache", 60), ("befund", 5000), ("geraet", 300), ("fehlercode", 100)):
        d[f] = _s(roh.get(f), n)
    for f in ("adresse", "name", "telefon", "befund"):
        if not d[f]:
            marke(f)

    kat = kategorie_von(roh.get("kategorie"))
    if not kat:
        kat = "Sonstiges"
        marke("kategorie")
    d["kategorie"] = kat
    dr = dringlichkeit_von(roh.get("dringlichkeit"))
    if not dr:
        dr = "normal"
        marke("dringlichkeit")
    d["dringlichkeit"] = dr
    art = art_von(roh.get("art"))
    if not art:
        marke("art")
    d["art"] = ART_LABEL.get(art, "Kleinreparatur")
    d["bereits_geloest"] = "ja" if bool_von(roh.get("bereits_geloest")) else "nein"
    d["zusammenfassung_deutsch"] = _s(roh.get("zusammenfassung_deutsch"), 5000) or d["befund"]

    punkte = []
    pp = roh.get("pruefpunkte")
    if isinstance(pp, list):
        for p in pp[:50]:
            if isinstance(p, dict) and _s(p.get("punkt"), 300):
                punkte.append({"punkt": _s(p.get("punkt"), 300),
                               "status": pruef_status_von(p.get("status")) or "nicht erkennbar"})
    d["pruefpunkte"] = punkte

    # Schutz vor erfundenen Nummern: die Endziffern muessen im Transkript vorkommen
    ziffern = re.sub(r"\D", "", transkript_text or "")
    tel = re.sub(r"\D", "", d["telefon"])
    if tel and transkript_text and tel[-7:] not in ziffern:
        marke("telefon")

    unsicher = [f for f in FELD_LABEL if f in unsicher and not (f in OPTIONAL and not d.get(f))]
    return d, unsicher


def transkript_aus_body(raw):
    """Holt den Transkripttext aus dem Body. Nimmt auch kaputtes JSON und reinen Text an,
    weil Mazed Text mit Anfuehrungszeichen unmaskiert in ein JSON-Muster einsetzen kann."""
    text = raw.decode("utf-8", "replace").strip()
    if not text:
        return ""
    try:
        d = json.loads(text)
    except ValueError:
        m = re.fullmatch(r'\{\s*"[^"]+"\s*:\s*"(.*)"\s*\}', text, re.S)
        return (m.group(1) if m else text).strip()
    return _text_aus_json(d)


def _text_aus_json(d):
    if isinstance(d, str):
        return d.strip()
    if isinstance(d, list):
        zeilen = []
        for m in d:
            if isinstance(m, dict):
                wer = _s(m.get("role") or m.get("speaker") or m.get("sprecher"), 40)
                was = _s(m.get("content") or m.get("text") or m.get("message"), 20000)
                if was:
                    zeilen.append(f"{wer}: {was}" if wer else was)
            elif isinstance(m, str) and m.strip():
                zeilen.append(m.strip())
        return "\n".join(zeilen)
    if isinstance(d, dict):
        for k in ("transkript", "transcript", "text", "gespraech", "conversation", "messages"):
            if k in d:
                t = _text_aus_json(d[k])
                if t:
                    return t
        texte = [v.strip() for v in d.values() if isinstance(v, str) and len(v.strip()) >= 20]
        return max(texte, key=len) if texte else ""
    return ""


def auslesen_gesperrt():
    """Das Auslesen kostet Guthaben beim Sprachmodell. Auf einer oeffentlichen App nur mit Passwort."""
    if not DASHBOARD_PASSWORD and HOST not in LOKALE_HOSTS:
        return "Das Auslesen ist auf einer öffentlich erreichbaren App ohne DASHBOARD_PASSWORD gesperrt."
    return ""


def vorschau_formular(d, unsicher, fehler=""):
    def marke(f):
        return ' <span class="badge b-dringend">bitte prüfen</span>' if f in unsicher else ""

    def feld(f, req=False, max_=300):
        return (f'<label>{esc(FELD_LABEL[f])}{marke(f)}<input name="{f}" value="{esc(d.get(f, ""))}" '
                f'maxlength="{max_}"{" required" if req else ""}></label>')

    def wahl(f, optionen):
        o = "".join(f'<option{" selected" if x == d.get(f) else ""}>{esc(x)}</option>' for x in optionen)
        return f'<label>{esc(FELD_LABEL[f])}{marke(f)}<select name="{f}">{o}</select></label>'

    def flaeche(f):
        return (f'<label>{esc(FELD_LABEL[f])}{marke(f)}'
                f'<textarea name="{f}" rows="3" maxlength="5000">{esc(d.get(f, ""))}</textarea></label>')

    pp = d.get("pruefpunkte") or []
    pp_liste = "".join(f"<li>{esc(p['punkt'])}: {esc(p['status'])}</li>" for p in pp) or "<li>keine</li>"
    err = ""
    if fehler:
        err = '<div class="warnung"><ul class="text">' + "".join(f"<li>{esc(x)}</li>" for x in fehler) + "</ul></div>"
    n = len(unsicher)
    kopf = (f'<div class="warnung">{n} Angabe(n) hat das Sprachmodell nicht sicher erkannt. '
            f'Sie sind unten markiert.</div>') if n else \
        '<div class="hinweis">Das Sprachmodell hat alles erkannt. Bitte trotzdem kurz prüfen.</div>'
    return f"""<h1>Gespräch übernehmen: Angaben prüfen</h1>{kopf}{err}
<form method="post" action="/gespraech/anlegen" class="formular">
{feld("adresse", True)}{feld("stiege", max_=30)}{feld("top", max_=50)}
{feld("name", max_=200)}{feld("telefon", max_=60)}{feld("sprache", max_=60)}
{wahl("kategorie", KATEGORIEN)}{wahl("dringlichkeit", DRINGLICHKEITEN)}{wahl("art", ["Kleinreparatur", "größere Arbeit"])}
{flaeche("befund")}{flaeche("zusammenfassung_deutsch")}
{feld("geraet")}{feld("fehlercode", max_=100)}{wahl("bereits_geloest", ["nein", "ja"])}
<input type="hidden" name="pruefpunkte" value="{esc(json.dumps(pp, ensure_ascii=False))}">
<p><strong>Prüfpunkte aus dem Gespräch</strong>{marke("pruefpunkte")}</p><ul class="text">{pp_liste}</ul>
<div class="aktionen"><button class="primaer">Ticket anlegen und Handwerker zuordnen</button>
<a href="/gespraech">Abbrechen</a></div></form>"""


def seite_gespraech(h, db, text="", fehler="", vorschau=None):
    if vorschau is not None:
        d, unsicher, fehlerliste = vorschau
        return h.html(layout(h, "Gespräch übernehmen", vorschau_formular(d, unsicher, fehlerliste), "gespraech"))
    err = f'<div class="warnung">{esc(fehler)}</div>' if fehler else ""
    if not transkript.konfiguriert():
        err += ('<div class="warnung">Das Sprachmodell ist noch nicht eingerichtet. Auf dem Server müssen '
                'LLM_API_KEY und LLM_MODEL gesetzt sein.</div>')
    body = f"""<h1>Gespräch übernehmen</h1>{err}
<p>Hier das Transkript eines Mazed-Calls einfügen. Ein Sprachmodell liest die Ticketfelder heraus. Danach prüfen
Sie die Angaben und legen das Ticket an. Die Zuordnung zum Handwerker läuft wie bei jedem anderen Ticket.</p>
<form method="post" action="/gespraech/auslesen" class="formular">
<label>Transkript<textarea name="transkript" rows="16" required maxlength="{transkript.MAX_ZEICHEN}">{esc(text)}</textarea></label>
<div class="aktionen"><button class="primaer">Auslesen</button></div></form>
<p class="klein">Ohne Sprachmodell geht es auch: Statt des Transkripts fertige Ticketdaten als JSON einfügen
(gleiche Feldnamen wie bei <code>POST /api/tickets</code>). Dann entfällt das Auslesen, die Prüfansicht bleibt.</p>
<p class="klein">Das Transkript enthält personenbezogene Daten. Zum Auslesen wird es an den eingestellten
Sprachmodell-Anbieter gesendet. Die App speichert es nicht.</p>"""
    h.html(layout(h, "Gespräch übernehmen", body, "gespraech"))


def fertige_ticketdaten(text):
    """Wer kein Sprachmodell hat, kann fertige Ticketdaten als JSON einfuegen (z. B. von Hand ausgewertet)."""
    t = (text or "").strip()
    if not t.startswith("{"):
        return None
    try:
        d = json.loads(t)
    except ValueError:
        return None
    return d if isinstance(d, dict) and ("adresse" in d or "kategorie" in d or "befund" in d) else None


def post_gespraech_auslesen(h, db):
    text = h.form().get("transkript", "")
    fertig = fertige_ticketdaten(text)
    if fertig is not None:  # kein Sprachmodell noetig, kostet nichts
        d, unsicher = felder_aus_modell(fertig, "")
        return seite_gespraech(h, db, vorschau=(d, unsicher, []))
    sperre = auslesen_gesperrt()
    if sperre:
        return seite_gespraech(h, db, text, sperre)
    try:
        roh = transkript.auslesen(text)
    except transkript.LLMFehler as e:
        return seite_gespraech(h, db, text, str(e))
    d, unsicher = felder_aus_modell(roh, text)
    seite_gespraech(h, db, vorschau=(d, unsicher, []))


def post_gespraech_anlegen(h, db):
    f = h.form()
    d = {k: f.get(k, "") for k in FELD_LABEL}
    c, fehler = validiere_ticket(d)
    if fehler:
        try:
            d["pruefpunkte"] = json.loads(d.get("pruefpunkte") or "[]")
        except ValueError:
            d["pruefpunkte"] = []
        return seite_gespraech(h, db, vorschau=(d, [], fehler))
    c["quelle"] = QUELLE_TRANSKRIPT  # ein Mensch hat die Felder im Formular gesehen, daher keine Pruefmarke
    with db:
        tid = ticket_anlegen(db, c, h.base())
    h.redirect(f"/ticket/{tid}", "Ticket aus dem Gespräch angelegt.")


def post_ticket_geprueft(h, db, tid):
    if not db.execute("SELECT 1 FROM tickets WHERE id=?", (tid,)).fetchone():
        return h.nicht_gefunden()
    with db:
        db.execute("UPDATE tickets SET pruefen='' WHERE id=?", (tid,))
    h.redirect(f"/ticket/{tid}", "Als geprüft markiert.")


# ---------------------------------------------------------------- Server

ROUTES = []


for _m, _p, _f in [
    ("GET", r"/", seite_dashboard),
    ("GET", r"/ticket/(\d+)", seite_ticket),
    ("POST", r"/ticket/(\d+)/status", post_ticket_status),
    ("POST", r"/ticket/(\d+)/geprueft", post_ticket_geprueft),
    ("GET", r"/gespraech", seite_gespraech),
    ("POST", r"/gespraech/auslesen", post_gespraech_auslesen),
    ("POST", r"/gespraech/anlegen", post_gespraech_anlegen),
    ("POST", r"/ticket/(\d+)/firma", post_ticket_firma),
    ("POST", r"/ticket/(\d+)/zuordnen", post_ticket_zuordnen),
    ("POST", r"/anfrage/(\d+)/freigeben", post_anfrage_freigeben),
    ("POST", r"/anfrage/(\d+)/empfaenger", post_anfrage_empfaenger),
    ("GET", r"/status/([A-Za-z0-9_\-]+)", seite_mieter),
    ("GET", r"/firmen", seite_firmen),
    ("GET", r"/firmen/neu", seite_firma_neu),
    ("POST", r"/firmen/neu", post_firma_neu),
    ("GET", r"/firmen/import", lambda h, db: seite_import(h, db)),
    ("POST", r"/firmen/import", post_import),
    ("GET", r"/firmen/(\d+)", seite_firma_bearbeiten),
    ("POST", r"/firmen/(\d+)", post_firma_bearbeiten),
    ("POST", r"/firmen/(\d+)/stamm", post_firma_stamm),
    ("POST", r"/api/tickets", api_ticket_anlegen),
    ("POST", r"/api/tickets/from-transcript", api_ticket_aus_transkript),
    ("POST", r"/api/find-contractor", api_find_contractor),
]:
    ROUTES.append((_m, re.compile(_p), _f))

MIME = {".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


class Handler(BaseHTTPRequestHandler):
    server_version = "Hausverwaltung"

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    # --- Antworten
    def base(self):
        host = self.headers.get("Host")
        if host and re.fullmatch(r"[A-Za-z0-9.\-:\[\]]+", host):
            return f"http://{host}"
        return DEFAULT_BASE

    def senden(self, data, ctype, status=200, extra=None):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def html(self, s, status=200):
        self.senden(s, "text/html; charset=utf-8", status)

    def json(self, obj, status=200):
        self.senden(json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8", status)

    def redirect(self, url, msg=""):
        if msg:
            url += ("&" if "?" in url else "?") + "msg=" + urllib.parse.quote(msg)
        self.send_response(303)
        self.send_header("Location", url)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def nicht_gefunden(self):
        self.html(layout(self, "Nicht gefunden", '<h1>Nicht gefunden</h1><p><a href="/">Zur Ticketliste</a></p>'), 404)

    # --- Eingaben
    _cache = None

    def body(self, limit):
        if self._cache is None:
            n = int(self.headers.get("Content-Length") or 0)
            if n > limit:
                raise ValueError("Body zu groß")
            self._cache = self.rfile.read(n)
        return self._cache

    def form(self):
        raw = self.body(1024 * 1024).decode("utf-8", "replace")
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}

    # --- Verteiler
    def dispatch(self, method):
        u = urllib.parse.urlparse(self.path)
        self.query = urllib.parse.parse_qs(u.query)
        path = u.path.rstrip("/") or "/"
        if method == "GET" and path == "/healthz":
            return self.senden("ok", "text/plain; charset=utf-8")
        if method == "GET" and path.startswith("/static/"):
            return self.statisch(path[len("/static/"):], STATIC_DIR)
        if method == "GET" and path.startswith("/demo/"):
            return self.statisch(path[len("/demo/"):], DEMO_DIR)
        oeffentlich = path in ("/api/tickets", "/api/tickets/from-transcript", "/api/find-contractor") or path.startswith("/status/")
        if not oeffentlich and not self.passwort_ok():
            return self.senden("Anmeldung erforderlich", "text/plain; charset=utf-8", 401,
                               {"WWW-Authenticate": 'Basic realm="Hausverwaltung", charset="UTF-8"'})
        db = get_db()
        try:
            gefunden = False
            for m, rx, fn in ROUTES:
                mt = rx.fullmatch(path)
                if mt and m == method:
                    fn(self, db, *[int(g) if g.isdigit() and rx.pattern.count("\\d+") else g for g in mt.groups()])
                    return
                if mt:
                    gefunden = True
            if gefunden:
                return self.senden("Methode nicht erlaubt", "text/plain; charset=utf-8", 405)
            self.nicht_gefunden()
        except Exception:
            traceback.print_exc()
            try:
                if path.startswith("/api/"):
                    self.json({"fehler": ["Interner Fehler."]}, 500)
                else:
                    self.html("<h1>Interner Fehler</h1><p>Details stehen im Terminal.</p>", 500)
            except Exception:
                pass
        finally:
            db.close()

    def passwort_ok(self):
        import base64
        if not DASHBOARD_PASSWORD:
            # Lokal ohne Passwort nutzbar. Auf der veröffentlichten App bleibt das Büro zu.
            return not os.environ.get("CURSOR_APP_ID", "").strip()
        auth = self.headers.get("Authorization", "")
        if not auth.lower().startswith("basic "):
            return False
        try:
            _, _, pw = base64.b64decode(auth[6:]).decode("utf-8").partition(":")
        except Exception:
            return False
        return hmac.compare_digest(pw, DASHBOARD_PASSWORD)

    def statisch(self, name, ordner):
        name = os.path.basename(urllib.parse.unquote(name))
        pfad = os.path.join(ordner, name)
        ext = os.path.splitext(name)[1].lower()
        if not os.path.isfile(pfad) or ext not in MIME:
            return self.nicht_gefunden()
        with open(pfad, "rb") as f:
            self.senden(f.read(), MIME[ext], extra={"Cache-Control": "no-cache"})


def migriere(db):
    """Bestehende SQLite-Dateien um die Spalten der find-contractor-Verknüpfung ergänzen."""
    cols = {r[1] for r in db.execute("PRAGMA table_info(tickets)")}
    if "informiert" not in cols:
        db.execute("ALTER TABLE tickets ADD COLUMN informiert INTEGER NOT NULL DEFAULT 0")
    for spalte in ("pruefen", "quelle"):
        if spalte not in cols:
            db.execute(f"ALTER TABLE tickets ADD COLUMN {spalte} TEXT NOT NULL DEFAULT ''")
    db.execute("""CREATE TABLE IF NOT EXISTS contractor_matches (
      token TEXT PRIMARY KEY,
      firma_id INTEGER NOT NULL REFERENCES firmen(id),
      erstellt TEXT NOT NULL,
      verwendet INTEGER NOT NULL DEFAULT 0
    )""")


def init_db(seed=True):
    db = get_db()
    with db:
        db.executescript(SCHEMA)
        migriere(db)
        if seed:
            beispieldaten(db)
    db.close()


def main():
    init_db(seed=os.environ.get("SEED_DEMO", "1") != "0")
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Hausverwaltung läuft: http://localhost:{PORT}  (beenden mit Strg+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nBeendet.")


if __name__ == "__main__":
    main()
