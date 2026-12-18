"""Mazed-Variablen kommen als Text an. Standardwerte aus der Mazed-Datei dürfen kein Ticket zum Scheitern bringen."""
import json
import unittest

from support import MitServer, app

JSON = {"Content-Type": "application/json"}
MAZED_STANDARD = {"adresse": "unbekannt", "stiege": "unbekannt", "top": "unbekannt", "name": "unbekannt",
                  "telefon": "unbekannt", "sprache": "unbekannt", "kategorie": "Sonstige", "dringlichkeit": "normal",
                  "art": "Kleinreperatur", "geraet": "nicht erkennbar", "fehlercode": "nicht erkennbar",
                  "befund": "nicht erkennbar", "pruefpunkte": "[]", "bereits_geloest": "nein",
                  "zusammenfassung_deutsch": "unbekannt"}


class MazedVariablen(MitServer):
    def setUp(self):
        super().setUp()
        self.firma("Berger", "Sanitär", "1030", stamm=1, notdienst=1)

    def test_pruefpunkte_als_leerer_json_text_wird_akzeptiert(self):
        s, r = self.anfrage("POST", "/api/tickets", MAZED_STANDARD, JSON)
        self.assertEqual(s, 201, r)

    def test_pruefpunkte_als_json_text_mit_inhalt(self):
        d = dict(MAZED_STANDARD, adresse="Beispielgasse 3, 1030 Wien", stiege="1", kategorie="Heizung", art="Kleinreparatur",
                 pruefpunkte=json.dumps([{"punkt": "Display", "status": "auffällig", "foto_url": "https://example.com/s.png"}]))
        s, r = self.anfrage("POST", "/api/tickets", d, JSON)
        self.assertEqual(s, 201, r)
        t = self.db.execute("SELECT * FROM tickets WHERE id=?", (r["id"],)).fetchone()
        self.assertEqual(json.loads(t["pruefpunkte"])[0]["foto"], "https://example.com/s.png")
        self.assertEqual(json.loads(t["fotos"]), ["https://example.com/s.png"])
        self.assertEqual(r["zugewiesene_firma"], "Berger")

    def test_kaputter_json_text_wird_abgelehnt(self):
        s, r = self.anfrage("POST", "/api/tickets", dict(MAZED_STANDARD, pruefpunkte="kein json"), JSON)
        self.assertEqual(s, 422)
        self.assertTrue(any("pruefpunkte" in f for f in r["fehler"]))

    def test_stiege_platzhalter_landet_nicht_in_der_adresse(self):
        d = dict(MAZED_STANDARD, adresse="Beispielgasse 3, 1030 Wien")
        s, r = self.anfrage("POST", "/api/tickets", d, JSON)
        t = self.db.execute("SELECT adresse FROM tickets WHERE id=?", (r["id"],)).fetchone()
        self.assertEqual(t["adresse"], "Beispielgasse 3, 1030 Wien")


if __name__ == "__main__":
    unittest.main()
