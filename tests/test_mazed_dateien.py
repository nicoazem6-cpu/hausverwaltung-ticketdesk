import json
import os
import unittest

from support import ROOT, app


class MazedDateien(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "mazed", "tool-create-ticket.json"), encoding="utf-8") as f:
            self.tool = json.load(f)
        self.props = self.tool["parameters"]["properties"]

    def test_prompt_beginnt_mit_datenschutz_und_ruft_find_contractor_vor_dem_ticket(self):
        with open(os.path.join(ROOT, "mazed", "agent-prompt.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("Datenschutz"))
        self.assertLess(text.index("Datenschutz"), text.index("Ablauf:"))
        self.assertIn("einverstanden", text)
        ende = text[text.index("Zum Schluss"):]
        self.assertLess(ende.index("find_contractor"), ende.index("create_ticket"))
        self.assertIn("nicht auf", ende)  # bei gelöstem Problem nicht aufrufen
        self.assertIn("gefunden = false", ende)

    def test_find_contractor_tool_ist_vollstaendig(self):
        with open(os.path.join(ROOT, "mazed", "tool-find-contractor.json"), encoding="utf-8") as f:
            t = json.load(f)
        self.assertEqual(t["name"], "find_contractor")
        self.assertTrue(t["webhook"]["url"].endswith("/api/find-contractor"))
        self.assertEqual(set(t["parameters"]["required"]), {"kategorie", "adresse", "dringlichkeit", "art"})
        p = t["parameters"]["properties"]
        self.assertEqual(p["kategorie"]["enum"], self.props["kategorie"]["enum"])
        self.assertEqual(p["art"]["enum"], self.props["art"]["enum"])
        self.assertEqual(p["dringlichkeit"]["enum"], self.props["dringlichkeit"]["enum"])
        self.assertNotIn("testkey", json.dumps(t))

    def test_prompt_vorhanden_und_nennt_notfallnummern(self):
        with open(os.path.join(ROOT, "mazed", "agent-prompt.md"), encoding="utf-8") as f:
            text = f.read()
        for wort in ("128", "122", "create_ticket", "find_contractor", "nicht erkennbar", "match_token"):
            self.assertIn(wort, text)

    def test_alle_enum_werte_versteht_die_api(self):
        for v in self.props["art"]["enum"]:
            self.assertIsNotNone(app.art_von(v), v)
        for v in self.props["dringlichkeit"]["enum"]:
            self.assertIsNotNone(app.dringlichkeit_von(v), v)
        for v in self.props["pruefpunkte"]["items"]["properties"]["status"]["enum"]:
            self.assertIsNotNone(app.pruef_status_von(v), v)
        for v in self.props["kategorie"]["enum"]:
            gewerk = app.gewerk_von(v)
            self.assertEqual(gewerk is None, v == "Sonstiges", v)

    def test_pflichtfelder_des_tools_enthalten_die_der_api(self):
        self.assertTrue({"adresse", "art"} <= set(self.tool["parameters"]["required"]))

    def test_beispiel_aus_dem_schema_wird_akzeptiert(self):
        d = {"adresse": "Beispielgasse 3, 1030 Wien", "kategorie": "Heizung", "dringlichkeit": "normal",
             "art": "Kleinreparatur", "befund": "x", "bereits_geloest": "nein", "zusammenfassung_deutsch": "y",
             "pruefpunkte": [{"punkt": "Display", "status": "nicht erkennbar", "foto_url": ""}]}
        self.assertEqual(set(d) - set(self.props), set())
        _, fehler = app.validiere_ticket(d)
        self.assertEqual(fehler, [])

    def test_keine_geheimnisse_im_schema(self):
        self.assertIn("<Wert von TICKET_API_KEY", json.dumps(self.tool))
        self.assertIn("match_token", self.props)
        self.assertNotIn("match_token", self.tool["parameters"]["required"])
        with open(os.path.join(ROOT, "mazed", "tool-find-contractor.json"), encoding="utf-8") as f:
            finde = json.load(f)
        self.assertEqual(finde["name"], "find_contractor")
        self.assertIn("<Wert von TICKET_API_KEY", json.dumps(finde))
        self.assertIn("/api/find-contractor", finde["webhook"]["url"])
        for feld in ("kategorie", "adresse", "dringlichkeit", "art"):
            self.assertIn(feld, finde["parameters"]["required"])

    def test_junkers_quelle_ist_eine_echte_adresse(self):
        with open(os.path.join(ROOT, "mazed", "knowledge-sources.txt"), encoding="utf-8") as f:
            zeilen = [z.strip() for z in f if z.strip() and not z.startswith("#") and "|" in z]
        junkers = [z for z in zeilen if z.lower().startswith("junkers")]
        self.assertTrue(junkers, zeilen)
        self.assertIn("https://www.bosch-homecomfort.com/", junkers[0])


if __name__ == "__main__":
    unittest.main()
