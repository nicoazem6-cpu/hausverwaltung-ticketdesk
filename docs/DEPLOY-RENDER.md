# Zwei Wege

Die Abgabe läuft über Grok Build: feste Adresse, Postgres, die Tickets bleiben nach einem Neustart. Das ist der Weg ohne Render-Rechnung.

Unten steht zusätzlich Render Free, falls die App doch dort liegen soll. Der Gratis-Tarif speichert nichts dauerhaft.

# Render Free: Schritt für Schritt

Ergebnis: eine feste Adresse wie `https://hausverwaltung-xxxx.onrender.com`, kostenlos, in Frankfurt.

## Was der kostenlose Tarif NICHT kann (bitte lesen)
- **Keine dauerhafte Datenbank.** Nach jedem Einschlafen, Neustart und Deploy ist sie leer. Die Beispielfirmen und Beispieltickets werden dann automatisch neu geladen. Alles, was du selbst angelegt hast, und alle Tickets aus echten Calls sind weg.
- **Schläft nach 15 Minuten ohne Anfrage ein.** Die erste Anfrage danach dauert etwa eine Minute. Ein Mazed-Call könnte dann beim ersten Tool-Aufruf zu lange warten.
- Ob Render für den Gratis-Tarif eine Zahlungskarte verlangt, konnte ich nicht klären. Wenn eine Zahlung verlangt wird: abbrechen.

**Vor jedem Call und vor jeder Aufnahme:** `https://DEINE-ADRESSE/healthz` im Browser öffnen, bis `ok` erscheint. Dann ist der Dienst wach. Alles in einem Zug aufnehmen.

## Schritte
1. [render.com](https://render.com) öffnen, **Get Started**, mit GitHub anmelden.
2. **New** (oben rechts), dann **Blueprint**.
3. GitHub-Zugriff erlauben (**Only select repositories**, `hausverwaltung-ticketdesk` anhaken). Repo wählen, **Connect**.
4. Render zeigt zwei Felder zum Ausfüllen:
   - `TICKET_API_KEY`: eine selbst ausgedachte Zeichenfolge, mindestens 20 Zeichen, Buchstaben und Zahlen. Das ist der Schlüssel, den Mazed mitschickt.
   - `DASHBOARD_PASSWORD`: ein Passwort für das Dashboard.
   Beide in einen Passwortmanager legen, nicht in Chat oder Repo.
5. **Apply** klicken. Warten, bis **Live** da steht.
6. Die Adresse steht oben auf der Dienstseite.

Alle anderen Werte (HOST, DB_PATH, SEED_DEMO, PYTHON_VERSION) stehen schon in `render.yaml`, dort nichts eintippen.

## Falls der Blueprint-Weg nicht klappt: von Hand
**New**, **Web Service**, Repo wählen, dann:

| Feld | Wert |
|---|---|
| Language | Python 3 |
| Region | Frankfurt |
| Branch | main |
| Build Command | `true` |
| Start Command | `python3 app.py` |
| Instance Type | Free |

Unter **Environment Variables**:

| Name | Wert |
|---|---|
| PYTHON_VERSION | 3.12.3 |
| HOST | 0.0.0.0 |
| DB_PATH | /tmp/hausverwaltung.db |
| SEED_DEMO | 1 |
| TICKET_API_KEY | selbst ausgedacht, mind. 20 Zeichen |
| DASHBOARD_PASSWORD | selbst ausgedacht |

Unter **Advanced**: Health Check Path `/healthz`.

## Prüfen
1. `https://DEINE-ADRESSE/healthz` zeigt `ok`.
2. `https://DEINE-ADRESSE/` fragt nach Benutzername (egal) und Passwort. Danach siehst du die Beispieltickets.

## Mazed (Mateo)
- `POST https://DEINE-ADRESSE/api/find-contractor` (Datei `mazed/tool-find-contractor.json`)
- `POST https://DEINE-ADRESSE/api/tickets` (Datei `mazed/tool-create-ticket.json`)
- Header bei beiden: `X-API-Key` mit dem Wert von `TICKET_API_KEY`, `Content-Type: application/json`
- Systemprompt: `mazed/agent-prompt.md`

## Später
- Jeder Push auf `main` löst einen neuen Deploy aus, die Datenbank ist danach leer (Beispieldaten kommen zurück).
- Nach dem Hackathon unter **Settings, Delete Service** löschen.
