-- Dieselbe Liste wie beispieldaten() in app.py. Nur Firmen, keine Mieterdaten.
INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm)
SELECT * FROM (VALUES
  ('Haustechnik Berger GmbH', 'Sanitär', '+43 1 715 11 20', 'office@berger-haustechnik.example', '1020, 1030, 1040', 1, 1),
  ('Elektro Novak e.U.', 'Elektro', '+43 1 715 22 30', 'service@novak-elektro.example', '1020, 1030, 1100', 1, 1),
  ('Installationen Gruber KG', 'Sanitär', '+43 1 715 33 40', 'angebote@gruber-installationen.example', '1020, 1030, 1110', 0, 0),
  ('Wärme und Wasser Hofer', 'Heizung', '+43 1 715 44 50', 'anfrage@hofer-waerme.example', 'alle', 1, 0),
  ('Elektrotechnik Maier GmbH', 'Elektro', '+43 1 715 55 60', 'kontakt@maier-elektrotechnik.example', '1030, 1100, 1110', 0, 0),
  ('Tischlerei Leitner GmbH', 'Tischler', '+43 1 715 66 70', 'office@tischlerei-leitner.example', '1010, 1040, 1060, 1070, 1100', 1, 1),
  ('Glaserei Sommer', 'Glaser', '+43 1 715 77 80', 'werkstatt@glaserei-sommer.example', '1050, 1060, 1070, 1100', 1, 1),
  ('Rohrfix Zehn GmbH', 'Sanitär', '+43 1 715 99 01', 'buero@rohrfix-zehn.example', '1100', 0, 1),
  ('Sanitär Kovacs GmbH', 'Sanitär', '+43 1 715 88 90', 'notdienst@sanitaer-kovacs.example', '1100, 1110, 1120', 1, 1)
) AS v(name, gewerk, telefon, email, bezirke, notdienst, stamm)
WHERE NOT EXISTS (SELECT 1 FROM firmen);
