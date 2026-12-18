import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import app  # noqa: E402

app.Handler.log_message = lambda *a, **k: None  # Testausgabe ruhig halten


class Basis(unittest.TestCase):
    """Jeder Test bekommt eine leere Datenbank ohne Beispieldaten."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.DB_PATH = os.path.join(self.tmp.name, "test.db")
        app.API_KEY = ""
        app.DASHBOARD_PASSWORD = ""
        app.init_db(seed=False)
        self.db = app.get_db()

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def firma(self, name, gewerk, bezirke, stamm=0, notdienst=0, email="auto"):
        if email == "auto":
            email = name.lower().replace(" ", "") + "@firma.example"
        with self.db:
            cur = self.db.execute(
                "INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm) VALUES (?,?,?,?,?,?,?)",
                (name, gewerk, "+43 1 000", email, bezirke, notdienst, stamm))
        return cur.lastrowid

    def ticket(self, **kw):
        daten = {"adresse": "Teststraße 1, 1020 Wien", "art": "kleinreparatur", "kategorie": "Rohrbruch"}
        daten.update(kw)
        c, fehler = app.validiere_ticket(daten)
        self.assertEqual(fehler, [])
        with self.db:
            tid = app.ticket_anlegen(self.db, c, "http://test")
        return self.db.execute(
            "SELECT t.*, f.name AS firma_name FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id WHERE t.id=?",
            (tid,)).fetchone()

    def anfragen(self, tid):
        return self.db.execute(
            "SELECT a.*, f.name AS fname FROM anfragen a JOIN firmen f ON f.id=a.firma_id WHERE ticket_id=?",
            (tid,)).fetchall()


class MitServer(Basis):
    def setUp(self):
        super().setUp()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def anfrage(self, methode, pfad, body=None, headers=None, roh=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        data = roh if roh is not None else (json.dumps(body).encode() if body is not None else None)
        c.request(methode, pfad, body=data, headers=headers or {})
        r = c.getresponse()
        text = r.read().decode("utf-8")
        c.close()
        try:
            return r.status, json.loads(text)
        except ValueError:
            return r.status, text
