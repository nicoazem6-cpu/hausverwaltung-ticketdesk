CREATE TABLE IF NOT EXISTS firmen (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  gewerk TEXT NOT NULL DEFAULT '',
  telefon TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  bezirke TEXT NOT NULL DEFAULT '',
  notdienst INTEGER NOT NULL DEFAULT 0,
  stamm INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tickets (
  id SERIAL PRIMARY KEY,
  token TEXT NOT NULL UNIQUE,
  erstellt TEXT NOT NULL,
  adresse TEXT NOT NULL,
  top TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL DEFAULT '',
  telefon TEXT NOT NULL DEFAULT '',
  sprache TEXT NOT NULL DEFAULT '',
  kategorie TEXT NOT NULL DEFAULT '',
  gewerk TEXT NOT NULL DEFAULT '',
  bezirk TEXT NOT NULL DEFAULT '',
  art TEXT NOT NULL,
  dringlichkeit TEXT NOT NULL DEFAULT 'normal',
  befund TEXT NOT NULL DEFAULT '',
  geraet TEXT NOT NULL DEFAULT '',
  fehlercode TEXT NOT NULL DEFAULT '',
  pruefpunkte TEXT NOT NULL DEFAULT '[]',
  fotos TEXT NOT NULL DEFAULT '[]',
  bereits_geloest INTEGER NOT NULL DEFAULT 0,
  zusammenfassung TEXT NOT NULL DEFAULT '',
  firma_id INTEGER REFERENCES firmen(id),
  status TEXT NOT NULL DEFAULT 'neu',
  hinweis TEXT NOT NULL DEFAULT '',
  informiert INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS contractor_matches (
  token TEXT PRIMARY KEY,
  firma_id INTEGER NOT NULL REFERENCES firmen(id),
  erstellt TEXT NOT NULL,
  verwendet INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS anfragen (
  id SERIAL PRIMARY KEY,
  ticket_id INTEGER NOT NULL REFERENCES tickets(id),
  firma_id INTEGER NOT NULL REFERENCES firmen(id),
  betreff TEXT NOT NULL,
  text TEXT NOT NULL,
  freigegeben INTEGER NOT NULL DEFAULT 0,
  freigegeben_am TEXT
);
