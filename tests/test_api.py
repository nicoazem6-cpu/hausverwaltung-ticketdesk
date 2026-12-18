import json
import unittest

from support import MitServer, app

GUELTIG = {"adresse": "Teststraße 1, 1020 Wien", "art": "kleinreparatur", "kategorie": "Rohrbruch",
           "fotos": ["https://example.com/a.jpg"], "pruefpunkte": [{"punkt": "Hahn", "status": "in Ordnung"}]}
JSON = {"Content-Type": "application/json"}


class Api(MitServer):
    def setUp(self):
        super().setUp()
        self.firma("Berger", "Sanitär", "1020", stamm=1, notdienst=1)

    def test_gueltiges_ticket_wird_angelegt_und_zugeordnet(self):
        s, r = self.anfrage("POST", "/api/tickets", GUELTIG, JSON)
        self.assertEqual(s, 201)
        self.assertEqual(r["zugewiesene_firma"], "Berger")
        self.assertEqual(r["status"], "Firma beauftragt")
        self.assertIn("/status/", r["statusseite"])

    def test_pflichtfeld_adresse_fehlt(self):
        d = dict(GUELTIG); del d["adresse"]
        s, r = self.anfrage("POST", "/api/tickets", d, JSON)
        self.assertEqual(s, 422)
        self.assertTrue(any("adresse" in f for f in r["fehler"]))

    def test_pflichtfeld_art_fehlt_oder_ungueltig(self):
        d = dict(GUELTIG); del d["art"]
        s, r = self.anfrage("POST", "/api/tickets", d, JSON)
        self.assertEqual(s, 422)
        self.assertTrue(any("art" in f for f in r["fehler"]))
        d["art"] = "irgendwas"
        self.assertEqual(self.anfrage("POST", "/api/tickets", d, JSON)[0], 422)

    def test_leerer_body_und_kein_json(self):
        self.assertEqual(self.anfrage("POST", "/api/tickets", {}, JSON)[0], 422)
        self.assertEqual(self.anfrage("POST", "/api/tickets", roh=b"kaputt", headers=JSON)[0], 400)

    def test_ungueltige_werte_werden_abgelehnt(self):
        for aenderung in ({"dringlichkeit": "sofort"}, {"fotos": ["javascript:alert(1)"]},
                          {"pruefpunkte": [{"punkt": "x", "status": "kaputt"}]}):
            d = dict(GUELTIG); d.update(aenderung)
            self.assertEqual(self.anfrage("POST", "/api/tickets", d, JSON)[0], 422, aenderung)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 0)

    def test_mazed_format_aus_dem_tool_schema(self):
        """Felder wie in docs/PROJEKT.md 9.2: stiege, zusammenfassung_deutsch, foto_url je Prüfpunkt."""
        d = {"adresse": "Teststraße 1, 1020 Wien", "stiege": "2", "top": "5", "kategorie": "Wasser",
             "art": "größere Arbeit", "dringlichkeit": "dringend", "bereits_geloest": "nein",
             "zusammenfassung_deutsch": "Zusammenfassung auf Deutsch",
             "pruefpunkte": [{"punkt": "Fleck", "status": "auffällig", "foto_url": "https://example.com/s1.png"},
                             {"punkt": "Geruch", "status": "nicht erkennbar", "foto_url": ""}]}
        s, r = self.anfrage("POST", "/api/tickets", d, JSON)
        self.assertEqual(s, 201, r)
        t = self.db.execute("SELECT * FROM tickets WHERE id=?", (r["id"],)).fetchone()
        self.assertIn("Stiege 2", t["adresse"])
        self.assertEqual(t["zusammenfassung"], "Zusammenfassung auf Deutsch")
        self.assertEqual(json.loads(t["fotos"]), ["https://example.com/s1.png"])
        self.assertEqual(json.loads(t["pruefpunkte"])[0]["foto"], "https://example.com/s1.png")
        self.assertEqual(t["gewerk"], "Sanitär")
        self.assertEqual(t["art"], "groessere_arbeit")
        d["pruefpunkte"][0]["foto_url"] = "kein-link"
        self.assertEqual(self.anfrage("POST", "/api/tickets", d, JSON)[0], 422)

    def test_art_schreibweisen(self):
        for roh, soll in (("Notfall", "notfall"), ("größere Arbeit", "groessere_arbeit"),
                          ("Groessere Arbeiten", "groessere_arbeit"), ("Kleinreparatur", "kleinreparatur")):
            self.assertEqual(app.art_von(roh), soll)

    def test_api_key_wird_erzwungen_wenn_gesetzt(self):
        app.API_KEY = "testkey1"
        self.assertEqual(self.anfrage("POST", "/api/tickets", GUELTIG, JSON)[0], 401)
        self.assertEqual(self.anfrage("POST", "/api/tickets", GUELTIG, {**JSON, "X-API-Key": "falsch"})[0], 401)
        self.assertEqual(self.anfrage("POST", "/api/tickets", GUELTIG, {**JSON, "X-API-Key": "testkey1"})[0], 201)
        self.assertEqual(self.anfrage("POST", "/api/tickets", GUELTIG,
                                      {**JSON, "Authorization": "Bearer testkey1"})[0], 201)

    def test_dashboard_passwort(self):
        import base64
        app.DASHBOARD_PASSWORD = "testpw1"
        self.assertEqual(self.anfrage("GET", "/")[0], 401)
        self.assertEqual(self.anfrage("GET", "/firmen")[0], 401)
        gut = {"Authorization": "Basic " + base64.b64encode(b"x:testpw1").decode()}
        schlecht = {"Authorization": "Basic " + base64.b64encode(b"x:falsch").decode()}
        self.assertEqual(self.anfrage("GET", "/", headers=gut)[0], 200)
        self.assertEqual(self.anfrage("GET", "/", headers=schlecht)[0], 401)
        # API und Mieterseite bleiben ohne Passwort erreichbar
        s, r = self.anfrage("POST", "/api/tickets", GUELTIG, JSON)
        self.assertEqual(s, 201)
        token = r["statusseite"].rsplit("/", 1)[1]
        self.assertEqual(self.anfrage("GET", f"/status/{token}")[0], 200)
        self.assertEqual(self.anfrage("GET", "/healthz")[0], 200)

    def test_mieterseite_zeigt_keine_firmenkontakte(self):
        s, r = self.anfrage("POST", "/api/tickets", GUELTIG, JSON)
        token = r["statusseite"].rsplit("/", 1)[1]
        s, seite = self.anfrage("GET", f"/status/{token}")
        self.assertNotIn("+43 1 000", seite)
        self.assertNotIn("firma.example", seite)
        self.assertEqual(self.anfrage("GET", "/status/unbekannt")[0], 404)

    def test_html_in_eingaben_wird_escaped(self):
        d = dict(GUELTIG); d["name"] = "<script>alert(1)</script>"; d["adresse"] = "<img src=x onerror=alert(1)> 1020"
        s, r = self.anfrage("POST", "/api/tickets", d, JSON)
        self.assertEqual(s, 201)
        for pfad in ("/", f"/ticket/{r['id']}"):
            seite = self.anfrage("GET", pfad)[1]
            self.assertNotIn("<script>alert", seite)
            self.assertNotIn("<img src=x", seite)


if __name__ == "__main__":
    unittest.main()
