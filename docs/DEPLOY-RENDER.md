# Nicht mehr der Weg

Nico will nichts bezahlen. Render wird nicht benutzt. Die App läuft über Grok Build, mit einer festen Adresse und einer Datenbank, die ihre Daten behält. Diese Anleitung bleibt nur als frühere Skizze.

# Deployment auf Render (Schritt für Schritt)

Ergebnis: eine feste Adresse wie `https://hausverwaltung-xxxx.onrender.com`, die Datenbank bleibt nach Neustarts erhalten.
Kosten laut Render-Preisseite (vor dem Start dort prüfen): Instanz "Starter" ca. 7 USD pro Monat plus Speicher ca. 0,25 USD pro GB und Monat.
Die kostenlose Stufe geht nicht, sie hat keine dauerhafte Disk und verliert die Daten.

## 1. Konto
1. https://render.com öffnen, **Get Started**, mit GitHub anmelden (derselbe Account wie das Repo).
2. Zahlungsdaten hinterlegen (Karte). Ohne sie gibt es keinen bezahlten Tarif.

## 2. Repo für Render freigeben
1. Render fragt beim Verbinden nach Zugriff auf GitHub. **Only select repositories** wählen und `hausverwaltung-ticketdesk` anhaken.

## 3. Dienst anlegen
1. Im Render-Dashboard **New** (oben rechts), dann **Blueprint**.
2. Repo `hausverwaltung-ticketdesk` wählen, **Connect**.
3. Render liest `render.yaml` und zeigt den Dienst "hausverwaltung" mit Disk. **Apply** klicken.
4. Warten, bis der Status **Live** zeigt (einige Minuten). Die Adresse steht oben auf der Dienstseite.
5. Falls Render die Datei beanstandet (z. B. Tarifname oder Disk-Größe), die Meldung an Claude Code weitergeben.

## 4. Zugangsdaten ablesen
1. Dienst "hausverwaltung", links **Environment**.
2. Bei `TICKET_API_KEY` und `DASHBOARD_PASSWORD` das Auge-Symbol klicken und die Werte kopieren. Render hat sie zufällig erzeugt.
3. Nicht in Chat, Repo oder `PROJEKT.md` einfügen. Nur in den Passwortmanager und in Mazed.

## 5. Prüfen
1. `https://DEINE-ADRESSE/healthz` im Browser öffnen. Es muss `ok` erscheinen.
2. `https://DEINE-ADRESSE/` öffnen. Der Browser fragt nach Benutzername und Passwort. Benutzername egal, Passwort ist `DASHBOARD_PASSWORD`.
3. Das Dashboard ist leer. Das ist richtig, die Beispieldaten sind online abgeschaltet.

## 6. Firmen anlegen (sonst wird nichts zugeordnet)
1. Seite **Firmen**, **Neue Firma**: mindestens einen Stammhandwerker pro Gewerk (Sanitär, Elektro) mit Bezirken, Notdienst und E-Mail anlegen.
2. Für die Angebotsanfrage zusätzlich mindestens zwei weitere Firmen desselben Gewerks mit E-Mail.
3. Oder: lokal `python3 scripts/import-firms.py --csv-only` ausführen und `output/firms-apify.csv` auf der Seite **CSV-Import** hochladen. Danach in der Liste Stamm und Notdienst setzen.

## 7. Mazed eintragen (Mateo)
- Ziel: `POST https://DEINE-ADRESSE/api/tickets`
- Header: `X-API-Key: <TICKET_API_KEY>` und `Content-Type: application/json`
- Felder: siehe `docs/PROJEKT.md`, Abschnitt 9.2.

## 8. Testticket
Mit Python lokal: in `.env` `APP_URL` und `TICKET_API_KEY` setzen, dann `python3 scripts/demo.py`.
Danach erscheinen drei Tickets im Dashboard.

## Später
- Jeder Push auf `main` wird automatisch neu ausgeliefert. Vorher die Tests laufen lassen.
- Die Disk ist kein Backup. Wichtige Firmendaten zusätzlich als CSV-Export aufheben.
- Nach dem Hackathon den Dienst unter **Settings, Delete Service** löschen, sonst läuft die Abrechnung weiter.
