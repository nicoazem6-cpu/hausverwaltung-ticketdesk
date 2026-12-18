import unittest

import support
from support import Basis, app


class Zuordnung(Basis):
    def setUp(self):
        super().setUp()
        self.berger = self.firma("Berger Sanitär", "Sanitär", "1020, 1030", stamm=1, notdienst=1)
        self.novak = self.firma("Novak Elektro", "Elektro", "1020", stamm=1, notdienst=1)
        self.gruber = self.firma("Gruber Installationen", "Installateur", "1020")
        self.hofer = self.firma("Hofer Heizung", "Heizung", "alle")
        self.fern = self.firma("Ferne Sanitär GmbH", "Sanitär", "1210")

    def test_notfall_geht_an_stammhandwerker(self):
        t = self.ticket(art="notfall", dringlichkeit="Notfall", kategorie="Wasserschaden")
        self.assertEqual(t["firma_id"], self.berger)
        self.assertEqual(t["status"], "Firma beauftragt")
        self.assertEqual(self.anfragen(t["id"]), [])

    def test_notfall_elektro_nimmt_elektro_stamm(self):
        t = self.ticket(art="notfall", kategorie="Stromausfall")
        self.assertEqual(t["firma_id"], self.novak)

    def test_kleinreparatur_geht_an_stammhandwerker_ohne_anfragen(self):
        t = self.ticket(art="kleinreparatur", kategorie="Siphon tropft")
        self.assertEqual(t["firma_id"], self.berger)
        self.assertEqual(t["status"], "Firma beauftragt")
        self.assertEqual(self.anfragen(t["id"]), [])

    def test_stammhandwerker_muss_den_bezirk_abdecken(self):
        t = self.ticket(art="kleinreparatur", adresse="Weg 1, 1210 Wien", kategorie="Abfluss")
        self.assertIsNone(t["firma_id"])
        self.assertEqual(t["status"], "neu")
        self.assertIn("Stammhandwerker", t["hinweis"])

    def test_notfall_ausserhalb_bezirk_faellt_auf_notdienst_zurueck_mit_hinweis(self):
        t = self.ticket(art="notfall", adresse="Weg 1, 1210 Wien", kategorie="Rohrbruch")
        self.assertEqual(t["firma_id"], self.berger)
        self.assertIn("Bezirk", t["hinweis"])

    def test_groessere_arbeit_stamm_plus_zwei_weitere_firmen(self):
        t = self.ticket(art="groessere_arbeit", kategorie="Badsanierung Leitungen")
        self.assertEqual(t["firma_id"], self.berger)
        self.assertEqual(t["status"], "neu")
        empfaenger = [a["firma_id"] for a in self.anfragen(t["id"])]
        self.assertEqual(len(empfaenger), 2)
        self.assertNotIn(self.berger, empfaenger)
        self.assertEqual(len(set(empfaenger)), 2)
        self.assertNotIn(self.novak, empfaenger)  # falsches Gewerk
        # Firma im Bezirk (Gruber) kommt vor der Firma aus 1210
        self.assertIn(self.gruber, empfaenger)

    def test_anfrage_mail_enthaelt_befund_und_fotos(self):
        t = self.ticket(art="groessere_arbeit", kategorie="Leitung", befund="Leitung in der Wand undicht",
                        fotos=["https://example.com/a.jpg", "https://example.com/b.jpg"])
        for a in self.anfragen(t["id"]):
            self.assertIn("Leitung in der Wand undicht", a["text"])
            self.assertIn("https://example.com/a.jpg", a["text"])
            self.assertIn("https://example.com/b.jpg", a["text"])
            self.assertNotIn("Marta", a["text"])

    def test_freigabe_markiert_nur_und_setzt_status(self):
        t = self.ticket(art="groessere_arbeit", kategorie="Leitung")
        a = self.anfragen(t["id"])[0]
        self.assertEqual(a["freigegeben"], 0)

        class FakeHandler:
            def __init__(self):
                self.ziel = None
            def redirect(self, url, msg=""):
                self.ziel = (url, msg)
            def nicht_gefunden(self):
                raise AssertionError("404")
        h = FakeHandler()
        app.post_anfrage_freigeben(h, self.db, a["id"])
        a2 = self.db.execute("SELECT * FROM anfragen WHERE id=?", (a["id"],)).fetchone()
        self.assertEqual(a2["freigegeben"], 1)
        self.assertTrue(a2["freigegeben_am"])
        status = self.db.execute("SELECT status FROM tickets WHERE id=?", (t["id"],)).fetchone()[0]
        self.assertEqual(status, "Angebote angefragt")

    def test_freigabe_ohne_email_wird_verweigert(self):
        self.db.execute("UPDATE firmen SET email=''")
        self.db.commit()
        t = self.ticket(art="groessere_arbeit", kategorie="Leitung")
        a = self.anfragen(t["id"])[0]

        class H:
            def redirect(self, url, msg=""):
                self.msg = msg
        h = H()
        app.post_anfrage_freigeben(h, self.db, a["id"])
        self.assertEqual(self.db.execute("SELECT freigegeben FROM anfragen WHERE id=?", (a["id"],)).fetchone()[0], 0)
        self.assertIn("E-Mail", h.msg)

    def test_bereits_geloest_wird_nicht_automatisch_zugeordnet(self):
        t = self.ticket(art="kleinreparatur", kategorie="Therme", bereits_geloest=True)
        self.assertIsNone(t["firma_id"])
        self.assertIn("gelöst", t["hinweis"])

    def test_unbekanntes_gewerk_bleibt_ohne_firma(self):
        t = self.ticket(art="kleinreparatur", kategorie="Ameisen")
        self.assertIsNone(t["firma_id"])
        self.assertIn("Gewerk", t["hinweis"])

    def test_notfall_als_dringlichkeit_geht_direkt_an_stamm_ohne_angebotsvergleich(self):
        """Im Mazed-Schema steckt der Notfall in dringlichkeit, art ist dann Kleinreparatur oder größere Arbeit."""
        t = self.ticket(art="groessere_arbeit", dringlichkeit="Notfall", kategorie="Leitung")
        self.assertEqual(t["firma_id"], self.berger)
        self.assertEqual(t["status"], "Firma beauftragt")
        self.assertEqual(self.anfragen(t["id"]), [])

    def test_gewerk_kommt_nur_aus_kategorie_nicht_aus_dem_befund(self):
        t = self.ticket(art="kleinreparatur", kategorie="Sonstiges", befund="Rohrbruch in der Küche")
        self.assertIsNone(t["firma_id"])

    def test_wiener_plz_wird_zu_bezirk(self):
        self.assertEqual(app.bezirk_tokens("1020, 1100"), {"2", "10"})
        self.assertEqual(app.ticket_bezirk("Hauptstraße 12, 1030 Wien", ""), {"3"})


if __name__ == "__main__":
    unittest.main()
