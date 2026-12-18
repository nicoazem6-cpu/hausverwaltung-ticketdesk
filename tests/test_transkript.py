import json
import os
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from support import MitServer, app  # noqa: F401  (support legt auch den Importpfad an)
import transkript

GUTE_ANTWORT = {
    "adresse": "Quellenstraße 1, 1100 Wien", "stiege": "2", "top": "14", "name": "Ayse Demir",
    "telefon": "+43 660 5550111", "sprache": "Türkisch", "kategorie": "Wasser", "dringlichkeit": "normal",
    "art": "Kleinreparatur", "befund": "Der Siphon unter dem Waschbecken tropft.", "geraet": "", "fehlercode": "",
    "bereits_geloest": "nein", "zusammenfassung_deutsch": "Siphon tropft, kleine Reparatur.",
    "pruefpunkte": [{"punkt": "Siphon unter dem Waschbecken", "status": "auffällig"}],
    "unsicher": ["stiege", "geraet", "fehlercode"],
}
TRANSKRIPT = ("Mieter: Guten Tag, ich wohne Quellenstraße 1, 1100 Wien, Stiege 2, Top 14. Ich heiße Ayse Demir, "
              "Telefon 0660 555 0111. Unter dem Waschbecken tropft der Siphon.")


class FakeLLM:
    """Spielt einen OpenAI-kompatiblen Anbieter auf einem lokalen Port."""

    def __init__(self):
        self.anfragen = []
        self.antwort = {"choices": [{"message": {"content": json.dumps(GUTE_ANTWORT)}}]}
        self.status = 200
        self.ohne_json_modus = False
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a, **k):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n).decode("utf-8"))
                fake.anfragen.append({"pfad": self.path, "auth": self.headers.get("Authorization"), "body": body})
                status, antwort = fake.status, fake.antwort
                if fake.ohne_json_modus and "response_format" in body:
                    status, antwort = 400, {"error": "response_format nicht unterstuetzt"}
                data = json.dumps(antwort).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def inhalt(self, d):
        self.antwort = {"choices": [{"message": {"content": json.dumps(d) if not isinstance(d, str) else d}}]}

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


class LLMBasis(MitServer):
    def setUp(self):
        super().setUp()
        self.llm = FakeLLM()
        self.env = mock.patch.dict(os.environ, {
            "LLM_API_KEY": "testllm1", "LLM_MODEL": "testmodell", "LLM_BASE_URL": self.llm.url})
        self.env.start()
        transkript._aufrufe.clear()
        self.alt_host = app.HOST

    def tearDown(self):
        app.HOST = self.alt_host
        self.env.stop()
        self.llm.stop()
        super().tearDown()

    def form(self, pfad, felder):
        return self.anfrage("POST", pfad, roh=urllib.parse.urlencode(felder).encode(),
                            headers={"Content-Type": "application/x-www-form-urlencoded"})


class TestFelderAusModell(unittest.TestCase):
    def test_gute_antwort_ergibt_exakte_werte(self):
        d, unsicher = app.felder_aus_modell(GUTE_ANTWORT, TRANSKRIPT)
        self.assertEqual((d["kategorie"], d["dringlichkeit"], d["art"]), ("Wasser", "normal", "Kleinreparatur"))
        self.assertEqual(d["bereits_geloest"], "nein")
        self.assertEqual(d["pruefpunkte"], [{"punkt": "Siphon unter dem Waschbecken", "status": "auffällig"}])
        # stiege ist gefuellt und vom Modell als unsicher genannt, geraet und fehlercode sind leer und optional
        self.assertEqual(unsicher, ["stiege"])

    def test_ungueltige_werte_werden_sicher_ersetzt_und_markiert(self):
        d, unsicher = app.felder_aus_modell(
            {**GUTE_ANTWORT, "kategorie": "Klempner", "dringlichkeit": "sofort", "art": "riesig"}, TRANSKRIPT)
        self.assertEqual((d["kategorie"], d["dringlichkeit"], d["art"]), ("Sonstiges", "normal", "Kleinreparatur"))
        for f in ("kategorie", "dringlichkeit", "art"):
            self.assertIn(f, unsicher)

    def test_art_und_kategorie_schreibweisen(self):
        d, _ = app.felder_aus_modell({**GUTE_ANTWORT, "art": "größere Arbeit", "kategorie": "Fenster/Türen",
                                      "dringlichkeit": "Notfall"}, TRANSKRIPT)
        self.assertEqual((d["art"], d["kategorie"], d["dringlichkeit"]), ("größere Arbeit", "Fenster/Türen", "Notfall"))
        d, _ = app.felder_aus_modell({**GUTE_ANTWORT, "art": "Grosse Arbeit"}, TRANSKRIPT)
        self.assertEqual(d["art"], "größere Arbeit")

    def test_fehlende_pflichtfelder_sind_markiert_leere_optionale_nicht(self):
        d, unsicher = app.felder_aus_modell({"kategorie": "Strom", "dringlichkeit": "dringend",
                                             "art": "Kleinreparatur", "unsicher": ["stiege", "top", "geraet"]}, "")
        for f in ("adresse", "name", "telefon", "befund"):
            self.assertIn(f, unsicher)
        for f in ("stiege", "top", "geraet", "fehlercode"):
            self.assertNotIn(f, unsicher)

    def test_erfundene_telefonnummer_wird_markiert(self):
        d, unsicher = app.felder_aus_modell({**GUTE_ANTWORT, "telefon": "+43 660 9999999"}, TRANSKRIPT)
        self.assertIn("telefon", unsicher)

    def test_muell_vom_modell_stuerzt_nicht_ab(self):
        d, unsicher = app.felder_aus_modell({"pruefpunkte": "kaputt", "unsicher": "adresse"}, "x")
        self.assertEqual(d["pruefpunkte"], [])
        d, unsicher = app.felder_aus_modell(None, "x")
        self.assertIn("adresse", unsicher)


class TestBody(unittest.TestCase):
    def test_formen(self):
        f = app.transkript_aus_body
        self.assertEqual(f(json.dumps({"transkript": "Hallo Welt"}).encode()), "Hallo Welt")
        self.assertEqual(f(json.dumps({"transcript": "Hallo"}).encode()), "Hallo")
        self.assertEqual(f(b"Nur Text ohne JSON"), "Nur Text ohne JSON")
        self.assertEqual(f(b'{"transkript": "Er sagte "hallo" und ging"}'), 'Er sagte "hallo" und ging')
        liste = [{"role": "Mieter", "content": "Mein Siphon tropft"}, {"role": "Agent", "content": "Verstanden"}]
        self.assertEqual(f(json.dumps({"transkript": liste}).encode()), "Mieter: Mein Siphon tropft\nAgent: Verstanden")
        self.assertEqual(f(b""), "")
        self.assertEqual(f(b"{}"), "")


class TestPrompt(unittest.TestCase):
    def test_prompt_nennt_die_exakten_werte(self):
        for wort in app.KATEGORIEN + app.DRINGLICHKEITEN + ["Kleinreparatur", "größere Arbeit", "in Ordnung",
                                                            "auffällig", "nicht erkennbar"]:
            self.assertIn(f'"{wort}"', transkript.SYSTEM_PROMPT)


class TestEndpunkt(LLMBasis):
    def aufruf(self, body=None, headers=None, roh=None):
        return self.anfrage("POST", "/api/tickets/from-transcript", body=body, headers=headers, roh=roh)

    def test_ticket_wird_angelegt_und_zugeordnet(self):
        fid = self.firma("Wasser Wien", "Sanitär", "10", stamm=1)
        st, antwort = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 201, antwort)
        t = self.db.execute("SELECT * FROM tickets WHERE id=?", (antwort["id"],)).fetchone()
        self.assertEqual(t["adresse"], "Quellenstraße 1, 1100 Wien, Stiege 2")
        self.assertEqual((t["kategorie"], t["art"], t["dringlichkeit"]), ("Wasser", "kleinreparatur", "normal"))
        self.assertEqual(t["firma_id"], fid)
        self.assertEqual(t["status"], "Firma beauftragt")
        self.assertEqual(t["quelle"], "Gesprächstranskript")
        self.assertEqual(antwort["zugewiesene_firma"], "Wasser Wien")
        self.assertEqual(antwort["bitte_pruefen"], ["stiege"])
        self.assertEqual(t["pruefen"], "Stiege")
        # Anfrage an den Anbieter: Schluessel, Modell, nur das Transkript im user-Teil
        a = self.llm.anfragen[0]
        self.assertEqual(a["auth"], "Bearer testllm1")
        self.assertEqual(a["pfad"], "/v1/chat/completions")
        self.assertEqual(a["body"]["model"], "testmodell")
        self.assertIn("Quellenstraße 1", a["body"]["messages"][1]["content"])

    def test_notfall_aus_dem_transkript_geht_an_stamm_mit_notdienst(self):
        self.firma("Gas Nacht", "Sanitär", "10", stamm=1, notdienst=1)
        self.llm.inhalt({**GUTE_ANTWORT, "dringlichkeit": "Notfall", "kategorie": "Heizung"})
        st, antwort = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 201)
        self.assertEqual(antwort["zugewiesene_firma"], "Gas Nacht")

    def test_fehlende_adresse_legt_trotzdem_ein_markiertes_ticket_an(self):
        self.llm.inhalt({**GUTE_ANTWORT, "adresse": ""})
        st, antwort = self.aufruf({"transkript": "Es tropft irgendwo."})
        self.assertEqual(st, 201)
        self.assertIn("adresse", antwort["bitte_pruefen"])
        t = self.db.execute("SELECT * FROM tickets WHERE id=?", (antwort["id"],)).fetchone()
        self.assertEqual(t["adresse"], "Adresse fehlt, bitte prüfen, Stiege 2")
        _, seite = self.anfrage("GET", "/")
        self.assertIn("Bitte prüfen: Adresse", seite)

    def test_kaputtes_json_und_reiner_text_werden_angenommen(self):
        st, _ = self.aufruf(roh=b'{"transkript": "Er sagte "hallo", Siphon tropft"}')
        self.assertEqual(st, 201)
        st, _ = self.aufruf(roh="Reiner Text vom Gespräch".encode())
        self.assertEqual(st, 201)
        self.assertIn("Er sagte", self.llm.anfragen[0]["body"]["messages"][1]["content"])

    def test_leeres_transkript(self):
        st, antwort = self.aufruf({"transkript": "  "})
        self.assertEqual(st, 422)
        self.assertEqual(self.llm.anfragen, [])

    def test_nicht_eingerichtet(self):
        with mock.patch.dict(os.environ, {"LLM_API_KEY": ""}):
            st, antwort = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 503)
        self.assertIn("LLM_API_KEY", antwort["fehler"][0])

    def test_anbieter_fehler_werden_ehrlich_gemeldet_ohne_schluessel(self):
        self.llm.status = 401
        self.llm.antwort = {"error": "Falscher Schluessel testllm1"}
        st, antwort = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 502)
        self.assertIn("abgelehnt", antwort["fehler"][0])
        self.assertNotIn("testllm1", json.dumps(antwort))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 0)

    def test_antwort_ohne_json_ist_502(self):
        self.llm.inhalt("Ich kann dabei leider nicht helfen.")
        st, antwort = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 502)

    def test_json_in_codeblock_wird_gelesen(self):
        self.llm.inhalt("```json\n" + json.dumps(GUTE_ANTWORT) + "\n```")
        st, _ = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 201)

    def test_anbieter_ohne_json_modus_bekommt_zweiten_versuch(self):
        self.llm.ohne_json_modus = True
        st, _ = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 201)
        self.assertEqual(len(self.llm.anfragen), 2)
        self.assertNotIn("response_format", self.llm.anfragen[1]["body"])

    def test_api_schluessel_pflicht(self):
        app.API_KEY = "testkey1"
        st, _ = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 401)
        self.assertEqual(self.llm.anfragen, [])
        st, _ = self.aufruf({"transkript": TRANSKRIPT}, headers={"X-API-Key": "testkey1"})
        self.assertEqual(st, 201)

    def test_ohne_schluessel_nur_lokal(self):
        app.HOST = "0.0.0.0"
        st, antwort = self.aufruf({"transkript": TRANSKRIPT})
        self.assertEqual(st, 401)
        self.assertIn("TICKET_API_KEY", antwort["fehler"][0])
        self.assertEqual(self.llm.anfragen, [])

    def test_drossel(self):
        with mock.patch.object(transkript, "DROSSEL_ANZAHL", 2):
            self.assertEqual(self.aufruf({"transkript": TRANSKRIPT})[0], 201)
            self.assertEqual(self.aufruf({"transkript": TRANSKRIPT})[0], 201)
            self.assertEqual(self.aufruf({"transkript": TRANSKRIPT})[0], 429)


class TestSeite(LLMBasis):
    def test_formular_und_navigation(self):
        st, seite = self.anfrage("GET", "/gespraech")
        self.assertEqual(st, 200)
        self.assertIn("<textarea", seite)
        self.assertIn("Gespräch übernehmen", seite)
        self.assertNotIn("noch nicht eingerichtet", seite)
        with mock.patch.dict(os.environ, {"LLM_MODEL": ""}):
            _, seite = self.anfrage("GET", "/gespraech")
        self.assertIn("noch nicht eingerichtet", seite)

    def test_auslesen_zeigt_vorschau_mit_markierung(self):
        self.llm.inhalt({**GUTE_ANTWORT, "kategorie": "Klempner"})
        st, seite = self.form("/gespraech/auslesen", {"transkript": TRANSKRIPT})
        self.assertEqual(st, 200)
        self.assertIn("Angaben prüfen", seite)
        self.assertIn("Quellenstraße 1, 1100 Wien", seite)
        self.assertIn("bitte prüfen", seite)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 0)  # noch kein Ticket

    def test_fertige_ticketdaten_brauchen_kein_sprachmodell(self):
        with mock.patch.dict(os.environ, {"LLM_API_KEY": "", "LLM_MODEL": ""}):
            app.HOST = "0.0.0.0"  # selbst auf einer oeffentlichen App ohne Passwort kostenlos erlaubt
            st, seite = self.form("/gespraech/auslesen", {"transkript": json.dumps(GUTE_ANTWORT)})
        self.assertEqual(st, 200)
        self.assertIn("Angaben prüfen", seite)
        self.assertIn("Ayse Demir", seite)
        self.assertEqual(self.llm.anfragen, [])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 0)

    def test_anlegen_aus_dem_formular(self):
        fid = self.firma("Wasser Wien", "Sanitär", "10", stamm=1)
        st, _ = self.form("/gespraech/anlegen", {
            "adresse": "Quellenstraße 1, 1100 Wien", "stiege": "2", "top": "14", "name": "Ayse Demir",
            "telefon": "+43 660 5550111", "sprache": "Türkisch", "kategorie": "Wasser",
            "dringlichkeit": "normal", "art": "Kleinreparatur", "befund": "Siphon tropft",
            "zusammenfassung_deutsch": "Siphon tropft.", "geraet": "", "fehlercode": "",
            "bereits_geloest": "nein",
            "pruefpunkte": json.dumps([{"punkt": "Siphon", "status": "auffällig"}], ensure_ascii=False)})
        self.assertEqual(st, 303)
        t = self.db.execute("SELECT * FROM tickets").fetchone()
        self.assertEqual(t["firma_id"], fid)
        self.assertEqual(t["quelle"], "Gesprächstranskript")
        self.assertEqual(t["pruefen"], "")  # ein Mensch hat das Formular gesehen
        self.assertEqual(json.loads(t["pruefpunkte"])[0]["punkt"], "Siphon")
        _, seite = self.anfrage("GET", f"/ticket/{t['id']}")
        self.assertIn("Quelle: Gesprächstranskript", seite)

    def test_anlegen_ohne_adresse_zeigt_formular_mit_fehler(self):
        st, seite = self.form("/gespraech/anlegen", {"adresse": "", "art": "Kleinreparatur",
                                                      "kategorie": "Wasser", "pruefpunkte": "[]"})
        self.assertEqual(st, 200)
        self.assertIn("adresse fehlt", seite)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 0)

    def test_fehler_des_anbieters_erscheinen_auf_der_seite_und_der_text_bleibt(self):
        self.llm.status = 429
        st, seite = self.form("/gespraech/auslesen", {"transkript": TRANSKRIPT})
        self.assertEqual(st, 200)
        self.assertIn("Limit", seite)
        self.assertIn("Quellenstraße 1", seite)

    def test_oeffentliche_app_ohne_passwort_sperrt_das_auslesen(self):
        app.HOST = "0.0.0.0"
        st, seite = self.form("/gespraech/auslesen", {"transkript": TRANSKRIPT})
        self.assertIn("gesperrt", seite)
        self.assertEqual(self.llm.anfragen, [])

    def test_geprueft_entfernt_die_markierung(self):
        _, antwort = self.anfrage("POST", "/api/tickets/from-transcript", body={"transkript": TRANSKRIPT})
        tid = antwort["id"]
        _, seite = self.anfrage("GET", f"/ticket/{tid}")
        self.assertIn("Bitte prüfen:", seite)
        st, _ = self.form(f"/ticket/{tid}/geprueft", {})
        self.assertEqual(st, 303)
        _, seite = self.anfrage("GET", f"/ticket/{tid}")
        self.assertNotIn("Bitte prüfen:", seite)

    def test_alte_datenbank_bekommt_die_neuen_spalten(self):
        try:
            self.db.execute("ALTER TABLE tickets DROP COLUMN pruefen")
            self.db.execute("ALTER TABLE tickets DROP COLUMN quelle")
        except Exception:
            self.skipTest("Diese SQLite-Version kann keine Spalten löschen.")
        with self.db:
            app.migriere(self.db)
        spalten = {r[1] for r in self.db.execute("PRAGMA table_info(tickets)")}
        self.assertTrue({"pruefen", "quelle"} <= spalten)


if __name__ == "__main__":
    unittest.main()
