import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import support
from support import Basis, ROOT, app


class CsvImport(Basis):
    ZEILEN = [
        {"title": "Rohrprofi GmbH", "categoryName": "Installateur", "postalCode": "1050", "phone": "+43 1 555 77 01",
         "emails/0": "info@rohrprofi.example"},
        {"title": "Alt KG", "categoryName": "Installateur", "permanentlyClosed": "true"},
        {"title": "", "categoryName": "Elektriker"},
        {"title": "Glas Huber", "categoryName": "Glaser", "address": "Gasse 2, 1100 Wien", "phone": "+43 1 555 77 02"},
    ]

    def test_import_mapping_doppelte_und_geschlossene(self):
        with self.db:
            s = app.csv_importieren(self.db, self.ZEILEN)
        self.assertEqual((s["neu"], s["geschlossen"], s["ohne_name"]), (2, 1, 1))
        rohr = self.db.execute("SELECT * FROM firmen WHERE name='Rohrprofi GmbH'").fetchone()
        self.assertEqual((rohr["gewerk"], rohr["email"], rohr["bezirke"], rohr["stamm"], rohr["notdienst"]),
                         ("Sanitär", "info@rohrprofi.example", "1050", 0, 0))
        glas = self.db.execute("SELECT * FROM firmen WHERE name='Glas Huber'").fetchone()
        self.assertEqual((glas["gewerk"], glas["bezirke"]), ("Glaser", "1100"))
        with self.db:
            s2 = app.csv_importieren(self.db, self.ZEILEN)
        self.assertEqual(s2["neu"], 0)
        self.assertEqual(s2["doppelt"], 2)

    def test_csv_mit_semikolon_und_windows_kodierung(self):
        daten = "title;categoryName;postalCode\nMüller Elektrik;Elektriker;1030\n".encode("cp1252")
        zeilen = app.csv_lesen(daten)
        self.assertEqual(zeilen[0]["title"], "Müller Elektrik")


class FakeApi(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        eingabe = json.loads(self.rfile.read(n))
        if "apify" in self.path or "acts" in self.path:
            such = eingabe["searchStringsArray"][0]
            gewerk = such.split()[0]
            out = [{"title": f"{gewerk} Beispiel {i}", "categoryName": gewerk, "postalCode": "1020",
                    "phone": f"+43 1 555 00 0{i}", "emails": [f"k{i}@{gewerk.lower()}.example"]} for i in range(2)]
            self.antwort(200, out)
        else:
            if self.headers.get("Authorization") != "Bearer test-key":
                return self.antwort(401, {"error": "auth"})
            if "kaputt" in eingabe["url_to_scrape"]:
                return self.antwort(500, {"error": "boom"})
            self.antwort(200, {"result": {"markdown_content": "# Codes\nF.28 Zuendung erfolglos"}})

    def antwort(self, status, obj):
        b = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


class Skripte(Basis):
    """Die Skripte laufen gegen einen lokalen Fake-Server, nicht gegen echte Dienste."""

    def setUp(self):
        super().setUp()
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeApi)
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.fake.server_address[1]}"
        self.env = {**os.environ, "DB_PATH": app.DB_PATH, "APIFY_TOKEN": "t", "APIFY_BASE_URL": self.url,
                    "OLOSTEP_API_KEY": "test-key", "OLOSTEP_BASE_URL": self.url, "TICKET_API_KEY": ""}

    def tearDown(self):
        self.fake.shutdown()
        self.fake.server_close()
        super().tearDown()

    def lauf(self, *args, env=None):
        return subprocess.run([sys.executable, *args], cwd=ROOT, env=env or self.env, capture_output=True, text=True)

    def test_import_firms_holt_drei_suchen_und_importiert(self):
        r = self.lauf("scripts/import-firms.py", "--limit", "2")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        namen = [x[0] for x in self.db.execute("SELECT name FROM firmen")]
        self.assertEqual(len(namen), 6)
        self.assertTrue(any(n.startswith("Glaser") for n in namen))
        mail = self.db.execute("SELECT email FROM firmen WHERE name='Elektriker Beispiel 0'").fetchone()[0]
        self.assertEqual(mail, "k0@elektriker.example")

    def test_import_firms_ohne_token_bricht_ab(self):
        env = {k: v for k, v in self.env.items() if k != "APIFY_TOKEN"}
        r = self.lauf("scripts/import-firms.py", env=env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("APIFY_TOKEN", r.stderr)

    def test_build_knowledge_schreibt_datei(self):
        ziel = os.path.join(ROOT, "mazed", "knowledge", "fehlercodes.txt")
        vorher = open(ziel, "rb").read() if os.path.exists(ziel) else None
        try:
            r = self.lauf("scripts/build-knowledge.py")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            with open(ziel, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("# Vaillant", text)
            self.assertIn("# Viessmann", text)
            self.assertIn("# Junkers", text)
            self.assertIn("F.28", text)
            self.assertNotIn("Fuer Junkers", r.stderr)
        finally:
            if vorher is None:
                if os.path.exists(ziel):
                    os.remove(ziel)
            else:
                open(ziel, "wb").write(vorher)


class Demo(Basis):
    def test_demo_payloads_sind_gueltig_und_liefern_erwartete_zuordnung(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("demo", os.path.join(ROOT, "scripts", "demo.py"))
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        with self.db:
            app.beispieldaten(self.db)
            self.db.execute("DELETE FROM anfragen")
            self.db.execute("DELETE FROM tickets")
        ergebnisse = []
        for payload in demo.demo_tickets("http://test"):
            c, fehler = app.validiere_ticket(payload)
            self.assertEqual(fehler, [], payload["kategorie"])
            with self.db:
                tid = app.ticket_anlegen(self.db, c, "http://test")
            ergebnisse.append(self.db.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone())
        therme, siphon, fleck = ergebnisse
        self.assertEqual(therme["bereits_geloest"], 1)
        self.assertEqual(therme["fehlercode"], "F.22")
        self.assertIn("Stiege 1", therme["adresse"])
        self.assertTrue(therme["zusammenfassung"])
        self.assertEqual(len(json.loads(therme["fotos"])), 1)
        self.assertEqual(siphon["sprache"], "Türkisch")
        self.assertEqual(siphon["status"], "Firma beauftragt")
        n = self.db.execute("SELECT COUNT(*) FROM anfragen WHERE ticket_id=?", (fleck["id"],)).fetchone()[0]
        self.assertEqual(n, 2)
        self.assertIsNotNone(fleck["firma_id"])  # Stamm + 2 Anfragen = drei Firmen


class Secrets(unittest.TestCase):
    def test_keine_keys_im_repo_und_env_ist_ignoriert(self):
        r = subprocess.run([sys.executable, "scripts/check-secrets.py"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
