# Wie dieses Projekt mit Grok Build gebaut wurde

Dieses Protokoll ist für die Hackathon-Abgabe. Die App selbst (Tickets, Dashboard, Zuordnung) wurde vorher mit Claude Code gebaut. Grok Build hat danach geprüft, ergänzt und veröffentlicht. Jeder Schritt steht unten, in der Reihenfolge der Arbeit.

## Schritt 1 — Sicherheitsprüfung

**Gefragt:** Gesamten Code und die ganze Git-Historie nach API-Keys durchsuchen (Mazed, Apify, Olostep, xAI/OpenAI/Anthropic, GitHub, Passwörter). Gefundene Keys nicht still löschen, sondern mit Anbieter, Datei, Commit und den ersten 4 Zeichen melden. Prüfen, dass Keys nur aus der Umgebung kommen, `.env` ignoriert wird und `.env.example` leere Platzhalter hat.

**Ergebnis:** Kein echter Schlüssel. Nico muss nichts rotieren.

Geprüft: `git log -p --all`, jeder Dateiinhalt aller 4 Commits auf `main` (`2f75b88`, `f253b63`, `9a5729d`, `757565e`), plus `python3 scripts/check-secrets.py` (grün). gitleaks und trufflehog sind hier nicht installiert.

Einziger Muster-Treffer: das Wort `API_KEY` mit dem Testwert `test…` in `tests/test_api.py`, seit Commit `2f75b88`. Das ist ein Passwort nur für den automatischen Test, kein Konto bei einem Anbieter.

`.env` ist in `.gitignore`. `.env.example` enthält leere Platzhalter für `TICKET_API_KEY`, `DASHBOARD_PASSWORD`, `APIFY_TOKEN`, `OLOSTEP_API_KEY` und `MAZED_API_KEY`. Die Skripte lesen diese Namen nur aus der Umgebung.

**Dateien:** `docs/GROK_BUILD.md`, `docs/PROJEKT.md` (Abschnitt 13).

## Schritt 3 — Stammhandwerker während des Anrufs

**Gefragt:** `POST /api/find-contractor` mit demselben API-Schlüssel wie die Tickets. Der Agent bekommt Name, Telefon, ob Notdienst, und einen Satz zur Rückmeldung. Notfälle bevorzugen eine Firma mit Notdienst. Gibt es keine Firma, wird das ehrlich gesagt. Das spätere Ticket muss genau diese Firma bekommen und als „informiert“ zeigen.

**Gebaut:** Der Endpunkt sucht mit derselben Gewerk- und Bezirks-Logik wie die bisherige Zuordnung. Er legt ein `match_token` an. `create_ticket` nimmt dieses Token oder die `contractor_id`. Die Ticket-Detailseite zeigt dann das Badge „informiert“. Ohne Token bleibt alles wie bisher, ohne Badge. Im 10. Bezirk liegen zwei Sanitär-Stammfirmen: Rohrfix ohne Notdienst, Kovacs mit Notdienst.

**Dateien:** `app.py`, `tests/test_find_contractor.py`, `docs/PROJEKT.md`, `docs/GROK_BUILD.md`.

## Schritt 4 — Mazed-Dateien, Demo, Wissensquellen

**Gefragt:** Nur ergänzen, was fehlt. Prompt und Tool-Schema für find-contractor, Demo mit dem Aufruf davor, Junkers-Quelle, Tests. Echte Apify- und Olostep-Läufe nur, wenn Keys da sind.

**Gebaut:** Prompt und beide Tool-Dateien liegen in `mazed/`. Das Demo-Skript macht pro Beispiel erst find-contractor, dann das Ticket. Die Junkers-Zeile zeigt auf die Fehlercode-Suche von Bosch Home Comfort. Apify und Olostep wurden nicht echt aufgerufen: in der Umgebung gibt es keinen `APIFY_TOKEN` und keinen `OLOSTEP_API_KEY`. Die vorhandenen Tests gegen einen lokalen Ersatz-Server laufen weiter und sind grün (48 Tests).

**Dateien:** `mazed/agent-prompt.md`, `mazed/tool-find-contractor.json`, `mazed/tool-create-ticket.json`, `mazed/knowledge-sources.txt`, `mazed/README.md`, `scripts/demo.py`, `tests/test_mazed_dateien.py`, `tests/test_import_und_skripte.py`, `tests/test_find_contractor.py`, `docs/PROJEKT.md`.

## Schritt 2 — Feste Adresse im Internet

**Gefragt:** Die App dauerhaft erreichbar machen, ohne Render und ohne Kosten. Die Adresse soll nach einem Neustart dieselbe bleiben. Die Datenbank soll ihre Tickets behalten. Der API-Schlüssel und das Dashboard-Passwort bleiben. Ein paar echte Beispiel-Stammhandwerker sollen schon drin sein.

**Gebaut:** Grok Build veröffentlicht die App. SQLite auf der Festplatte würde bei einem Neustart leer sein, deshalb liegt eine Postgres-Datenbank in `cursor-app.json` und `migrations/`. Die bestehende Python-App (`python3 app.py`) bleibt für den Rechner und für die Tests. Dieselbe Bedienung läuft für die Veröffentlichung als Next.js-Server (`src/lib/server.js`), weil der Host so eine App startet. Firmen (Sanitär, Elektro, Tischler, Glaser, mehrere Bezirke, ein Teil mit Notdienst) kommen aus der Migration. Beispieltickets legt der erste Aufruf an. API-Schlüssel und Dashboard-Passwort kommen aus der Secrets-Karte, nicht aus dem Code. Lokal bleibt beides leer und das Büro offen. Auf der veröffentlichten App ist das Büro zu, solange das Passwort fehlt, und die Schnittstelle lehnt Anrufe ohne Schlüssel ab. Die Mieterseite bleibt über den Geheimlink offen.

**Dateien:** `cursor-app.json`, `migrations/`, `package.json`, `next.config.js`, `src/`, `scripts/migrate.mjs`, `scripts/copy-public.mjs`, `.gitignore`, `README.md`, `docs/DEPLOY-RENDER.md`, `docs/PROJEKT.md`.

## Schritt 6 — Sicherheitsprüfung vor dem öffentlichen Repo

**Gefragt:** Dieselbe Prüfung noch einmal, inklusive der neuen Commits.

**Ergebnis:** Wieder kein echter Schlüssel. Acht Commits, alle Dateien, dieselben Muster (Apify, OpenAI, Anthropic, GitHub, AWS, xAI, Slack, private Schlüssel, Bearer). `scripts/check-secrets.py` ist grün. Nico muss nichts rotieren. Die Test-Attrappe `test…` in `tests/test_api.py` ist weiterhin nur ein Test.

## Schritt 7 — Zusammenführung mit main

**Gefragt:** Der Pull Request hatte Konflikte, weil auf main inzwischen ebenfalls find-contractor, die Datenschutz-Zustimmung und Render Free gelandet sind.

**Gebaut:** Beides bleibt. Der Prompt beginnt mit der Zustimmung. Ein Notfall (Dringlichkeit Notfall) geht nur an den Stammhandwerker mit Notdienst, ohne Angebotsvergleich. Das Gewerk kommt aus der Kategorie, nicht aus dem Befund. Die Antwort enthält den Satz und das match_token und zusätzlich gefunden, firma und rueckmeldung. Render Free bleibt als Alternative in `render.yaml`. Die Abgabe läuft weiter über Grok Build. 63 Tests grün.

**Dateien:** `app.py`, `src/lib/server.js`, `src/lib/logic.js`, `mazed/agent-prompt.md`, `mazed/tool-find-contractor.json`, `render.yaml`, `docs/DEPLOY-RENDER.md`, `docs/PROJEKT.md`, `README.md`, `tests/test_find_contractor.py`.
