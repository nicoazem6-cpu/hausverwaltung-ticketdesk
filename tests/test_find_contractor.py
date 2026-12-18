import json
import unittest

from support import MitServer, app

JSON = {"Content-Type": "application/json"}
ANFRAGE = {"kategorie": "Wasser", "adresse": "Beispielgasse 3, 1030 Wien", "dringlichkeit": "normal",
           "art": "Kleinreparatur"}


class FindContractor(MitServer):
    def setUp(self):
        super().setUp()
        self.berger = self.firma("Berger Sanitär", "Sanitär", "1030", stamm=1, notdienst=1)
        self.novak = self.firma("Novak Elektro", "Elektro", "1030", stamm=1, notdienst=0)
        self.firma("Gruber Installationen", "Installateur", "1030")  # kein Stamm

    def finde(self, **aenderung):
        d = dict(ANFRAGE); d.update(aenderung)
        return self.anfrage("POST", "/api/find-contractor", d, JSON)

    def test_stammhandwerker_name_telefon_notdienst_und_rueckmeldung(self):
        s, r = self.finde()
        self.assertEqual(s, 200)
        self.assertTrue(r["gefunden"])
        self.assertEqual(r["firma"], {"name": "Berger Sanitär", "telefon": "+43 1 000", "notdienst": True})
        self.assertEqual(r["rueckmeldung"], "innerhalb von 2 Werktagen")

    def test_rueckmeldezeit_nach_dringlichkeit(self):
        self.assertEqual(self.finde(dringlichkeit="Notfall")[1]["rueckmeldung"], "innerhalb von 2 Stunden")
        self.assertEqual(self.finde(dringlichkeit="dringend")[1]["rueckmeldung"], "heute")
        self.assertEqual(self.finde(dringlichkeit="normal")[1]["rueckmeldung"], "innerhalb von 2 Werktagen")

    def test_elektro_stamm_ohne_notdienst_wird_im_notfall_nicht_genannt(self):
        s, r = self.finde(kategorie="Strom", dringlichkeit="Notfall")
        self.assertFalse(r["gefunden"])
        self.assertIsNone(r["firma"])
        self.assertIn("Notdienst", r["hinweis"])
        s, r = self.finde(kategorie="Strom", dringlichkeit="normal")
        self.assertEqual(r["firma"]["name"], "Novak Elektro")
        self.assertFalse(r["firma"]["notdienst"])

    def test_kein_passender_bezirk_wird_ehrlich_gemeldet(self):
        s, r = self.finde(adresse="Weg 1, 1210 Wien")
        self.assertEqual(s, 200)
        self.assertFalse(r["gefunden"])
        self.assertIsNone(r["firma"])
        self.assertIsNone(r["rueckmeldung"])
        self.assertIn("Bezirk 21", r["hinweis"])

    def test_sonstiges_hat_keinen_stammhandwerker(self):
        s, r = self.finde(kategorie="Sonstiges")
        self.assertFalse(r["gefunden"])
        self.assertIsNone(r["firma"])
        self.assertIn("Hausverwaltung", r["hinweis"])

    def test_groessere_arbeit_nennt_stamm_und_weist_auf_angebotsanfrage_hin(self):
        s, r = self.finde(art="größere Arbeit")
        self.assertEqual(r["firma"]["name"], "Berger Sanitär")
        self.assertIn("zwei weitere Firmen", r["hinweis"])

    def test_pflichtfelder_und_ungueltige_werte(self):
        for fehlt in ("kategorie", "adresse", "art"):
            d = dict(ANFRAGE); del d[fehlt]
            s, r = self.anfrage("POST", "/api/find-contractor", d, JSON)
            self.assertEqual(s, 422, fehlt)
            self.assertTrue(any(fehlt in f for f in r["fehler"]), fehlt)
        self.assertEqual(self.finde(art="irgendwas")[0], 422)
        self.assertEqual(self.finde(dringlichkeit="sofort")[0], 422)
        self.assertEqual(self.anfrage("POST", "/api/find-contractor", roh=b"kaputt", headers=JSON)[0], 400)

    def test_api_key_wird_erzwungen(self):
        app.API_KEY = "testkey1"
        self.assertEqual(self.finde()[0], 401)
        d = dict(ANFRAGE)
        s, r = self.anfrage("POST", "/api/find-contractor", d, {**JSON, "X-API-Key": "testkey1"})
        self.assertEqual(s, 200)

    def test_fragt_nichts_in_die_datenbank_hinein(self):
        self.finde()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 0)

    def test_create_ticket_weist_genau_die_genannte_firma_zu(self):
        """Mehrere Stammhandwerker, mehrere Faelle: find_contractor und create_ticket muessen uebereinstimmen."""
        self.firma("Zweiter Sanitär", "Sanitär", "1030, 1020", stamm=1, notdienst=1)
        self.firma("Dritter Sanitär", "Heizung", "alle", stamm=1, notdienst=1)
        faelle = [
            dict(kategorie="Wasser", adresse="A 1, 1030 Wien", dringlichkeit="normal", art="Kleinreparatur"),
            dict(kategorie="Heizung", adresse="A 1, 1020 Wien", dringlichkeit="Notfall", art="Kleinreparatur"),
            dict(kategorie="Wasser", adresse="A 1, 1030 Wien", dringlichkeit="dringend", art="größere Arbeit"),
            dict(kategorie="Wasser", adresse="A 1, 1210 Wien", dringlichkeit="Notfall", art="größere Arbeit"),
            dict(kategorie="Strom", adresse="A 1, 1030 Wien", dringlichkeit="normal", art="Kleinreparatur"),
            dict(kategorie="Wasser", adresse="A 1, 1100 Wien", dringlichkeit="normal", art="Kleinreparatur"),
        ]
        for f in faelle:
            s, vorab = self.anfrage("POST", "/api/find-contractor", f, JSON)
            self.assertEqual(s, 200)
            ticket = dict(f, befund="x", bereits_geloest="nein", zusammenfassung_deutsch="y")
            s, antwort = self.anfrage("POST", "/api/tickets", ticket, JSON)
            self.assertEqual(s, 201, antwort)
            erwartet = vorab["firma"]["name"] if vorab["gefunden"] else None
            self.assertEqual(antwort["zugewiesene_firma"], erwartet, f)


class StartMitBeispieldaten(unittest.TestCase):
    def test_leere_datenbank_wird_beim_start_geladen_gefuellte_nicht_doppelt(self):
        import os, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            app.DB_PATH = os.path.join(tmp, "x.db")
            app.init_db(seed=True)
            db = app.get_db()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM firmen").fetchone()[0], 5)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 3)
            db.close()
            app.init_db(seed=True)
            db = app.get_db()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM firmen").fetchone()[0], 5)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 3)
            db.close()


class RenderKonfiguration(unittest.TestCase):
    def test_render_yaml_ist_fuer_den_kostenlosen_plan(self):
        import os
        from support import ROOT
        with open(os.path.join(ROOT, "render.yaml"), encoding="utf-8") as f:
            zeilen = [z.split("#")[0].rstrip() for z in f.read().split("\n")]
        text = "\n".join(zeilen)
        self.assertIn("plan: free", text)
        self.assertNotIn("disk:", text)
        self.assertIn("region: frankfurt", text)
        self.assertRegex(text, r'key: SEED_DEMO\n\s+value: "1"')
        self.assertRegex(text, r"key: DB_PATH\n\s+value: /tmp/")
        self.assertRegex(text, r"key: HOST\n\s+value: 0\.0\.0\.0")
        for geheim in ("TICKET_API_KEY", "DASHBOARD_PASSWORD"):
            self.assertRegex(text, rf"key: {geheim}\n\s+sync: false")


if __name__ == "__main__":
    unittest.main()
