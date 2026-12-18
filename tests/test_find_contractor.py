import os
import subprocess
import sys
import unittest

from support import ROOT, MitServer


JSON = {"Content-Type": "application/json"}
SUCHE = {"kategorie": "Wasser", "adresse": "Quellenstraße 1, 1100 Wien",
         "dringlichkeit": "Notfall", "art": "Kleinreparatur"}


class FindContractor(MitServer):
    def setUp(self):
        super().setUp()
        # Niedrigere Id zuerst: ohne Notdienst. Ein Notfall muss trotzdem die Firma mit Notdienst nehmen.
        self.ohne = self.firma("Rohrfix Zehn", "Sanitär", "1100", stamm=1, notdienst=0)
        self.mit = self.firma("Sanitär Kovacs", "Sanitär", "1100, 1110", stamm=1, notdienst=1)
        self.firma("Elektro Novak", "Elektro", "1020", stamm=1, notdienst=1)

    def suchen(self, **kw):
        d = dict(SUCHE)
        d.update(kw)
        return self.anfrage("POST", "/api/find-contractor", d, JSON)

    def test_trifft_stammhandwerker_mit_bezirk_und_satz(self):
        s, r = self.suchen(dringlichkeit="normal", art="Kleinreparatur")
        self.assertEqual(s, 200, r)
        self.assertTrue(r["found"])
        self.assertEqual(r["name"], "Rohrfix Zehn")
        self.assertEqual(r["telefon"], "+43 1 000")
        self.assertFalse(r["notdienst"])
        self.assertEqual(r["gewerk"], "Sanitär")
        self.assertEqual(r["bezirk"], "10")
        self.assertIn("innerhalb von 2 Werktagen", r["reaktionszeit"])
        self.assertEqual(r["satz"], r["reaktionszeit"])
        self.assertTrue(r["match_token"])
        self.assertEqual(r["contractor_id"], self.ohne)

    def test_adresse_mit_zehnpunkt_ist_der_zehnte_bezirk(self):
        s, r = self.suchen(adresse="10., Simmeringer Hauptstraße 1", dringlichkeit="dringend")
        self.assertEqual(s, 200, r)
        self.assertEqual(r["bezirk"], "10")
        self.assertIn("heute", r["reaktionszeit"])
        self.assertNotIn("2 Stunden", r["reaktionszeit"])

    def test_notfall_bevorzugt_notdienst(self):
        s, r = self.suchen()
        self.assertEqual(s, 200, r)
        self.assertEqual(r["name"], "Sanitär Kovacs")
        self.assertTrue(r["notdienst"])
        self.assertIn("innerhalb von 2 Stunden", r["reaktionszeit"])

    def test_kein_treffer_wird_ehrlich_gesagt(self):
        s, r = self.suchen(kategorie="Strom", adresse="Weg 9, 1210 Wien", dringlichkeit="normal", art="Kleinreparatur")
        self.assertEqual(s, 200, r)
        self.assertFalse(r["found"])
        self.assertNotIn("name", r)
        self.assertNotIn("telefon", r)
        self.assertNotIn("match_token", r)
        self.assertIn("kein Stammhandwerker", r["satz"])
        self.assertIn("keine Firma", r["satz"])

    def test_sonstiges_hat_kein_gewerk_und_keine_erfundene_firma(self):
        s, r = self.suchen(kategorie="Sonstiges", dringlichkeit="normal", art="Kleinreparatur")
        self.assertEqual(s, 200, r)
        self.assertFalse(r["found"])
        self.assertIsNone(r["gewerk"])
        self.assertIn("keinem Gewerk", r["satz"])

    def test_pflichtfelder_werden_abgelehnt(self):
        for feld in ("kategorie", "adresse", "dringlichkeit", "art"):
            d = dict(SUCHE)
            del d[feld]
            s, r = self.anfrage("POST", "/api/find-contractor", d, JSON)
            self.assertEqual(s, 422, feld)
            self.assertTrue(any(feld in f for f in r["fehler"]), r)
        self.assertEqual(self.anfrage("POST", "/api/find-contractor", {"dringlichkeit": "sofort", **{k: SUCHE[k] for k in SUCHE if k != "dringlichkeit"}}, JSON)[0], 422)

    def test_token_weist_genau_diese_firma_zu_und_markiert_informiert(self):
        s, gefunden = self.suchen()
        self.assertEqual(gefunden["name"], "Sanitär Kovacs")
        # Danach würde die normale Suche eine andere Firma nehmen. Der Token muss trotzdem Kovacs behalten.
        with self.db:
            self.db.execute("UPDATE firmen SET notdienst=0 WHERE id=?", (self.mit,))
            self.db.execute("UPDATE firmen SET notdienst=1 WHERE id=?", (self.ohne,))
        ticket = {"adresse": "Quellenstraße 1, 1100 Wien", "kategorie": "Wasser", "dringlichkeit": "Notfall",
                  "art": "Kleinreparatur", "befund": "Rohr tropft", "bereits_geloest": "nein",
                  "zusammenfassung_deutsch": "Rohr tropft", "match_token": gefunden["match_token"]}
        s, r = self.anfrage("POST", "/api/tickets", ticket, JSON)
        self.assertEqual(s, 201, r)
        self.assertEqual(r["zugewiesene_firma"], "Sanitär Kovacs")
        self.assertTrue(r["informiert"])
        self.assertEqual(r["status"], "Firma beauftragt")
        seite = self.anfrage("GET", f"/ticket/{r['id']}")[1]
        self.assertIn("informiert", seite)
        self.assertIn("Sanitär Kovacs", seite)

    def test_contractor_id_ohne_token_wird_ebenfalls_uebernommen(self):
        s, gefunden = self.suchen(dringlichkeit="dringend", art="Kleinreparatur")
        ticket = {"adresse": "Quellenstraße 1, 1100 Wien", "kategorie": "Wasser", "dringlichkeit": "dringend",
                  "art": "Kleinreparatur", "contractor_id": gefunden["contractor_id"]}
        s, r = self.anfrage("POST", "/api/tickets", ticket, JSON)
        self.assertEqual(s, 201, r)
        self.assertEqual(r["zugewiesene_firma"], gefunden["name"])
        self.assertTrue(r["informiert"])

    def test_ohne_verknuepfung_bleibt_die_zuordnung_deterministisch_und_nicht_informiert(self):
        s, r = self.anfrage("POST", "/api/tickets",
                            {"adresse": "Quellenstraße 1, 1100 Wien", "kategorie": "Wasser",
                             "dringlichkeit": "normal", "art": "Kleinreparatur"}, JSON)
        self.assertEqual(s, 201, r)
        self.assertEqual(r["zugewiesene_firma"], "Rohrfix Zehn")
        self.assertFalse(r["informiert"])
        seite = self.anfrage("GET", f"/ticket/{r['id']}")[1]
        self.assertNotIn(">informiert<", seite)

    def test_api_key_gilt_auch_fuer_find_contractor(self):
        import app
        app.API_KEY = "testkey1"
        self.assertEqual(self.suchen()[0], 401)
        self.assertEqual(self.anfrage("POST", "/api/find-contractor", SUCHE,
                                      {**JSON, "X-API-Key": "testkey1"})[0], 200)


class DemoAblauf(MitServer):
    def test_demo_ruft_find_contractor_vor_jedem_ticket(self):
        with self.db:
            import app
            app.beispieldaten(self.db)
            self.db.execute("DELETE FROM anfragen")
            self.db.execute("DELETE FROM tickets")
        env = os.environ.copy()
        env["APP_URL"] = f"http://127.0.0.1:{self.port}"
        env["TICKET_API_KEY"] = ""
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "demo.py")],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("find-contractor"), 3)
        rows = self.db.execute(
            "SELECT id, sprache, art, bereits_geloest, informiert, firma_id, status, fehlercode FROM tickets ORDER BY id"
        ).fetchall()
        self.assertEqual(len(rows), 3)
        therme, siphon, fleck = rows
        self.assertEqual(therme["fehlercode"], "F.22")
        self.assertEqual(therme["bereits_geloest"], 1)
        self.assertEqual(therme["informiert"], 1)
        self.assertIsNotNone(therme["firma_id"])
        self.assertEqual(siphon["sprache"], "Türkisch")
        self.assertEqual(siphon["status"], "Firma beauftragt")
        self.assertEqual(siphon["informiert"], 1)
        self.assertEqual(fleck["art"], "groessere_arbeit")
        self.assertEqual(fleck["informiert"], 1)
        n = self.db.execute("SELECT COUNT(*) FROM anfragen WHERE ticket_id=?", (fleck["id"],)).fetchone()[0]
        self.assertEqual(n, 2)


if __name__ == "__main__":
    unittest.main()
