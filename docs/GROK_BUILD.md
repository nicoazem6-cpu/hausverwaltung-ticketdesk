# Wie dieses Projekt mit Grok Build gebaut wurde

Dieses Protokoll ist für die Hackathon-Abgabe. Die App selbst (Tickets, Dashboard, Zuordnung) wurde vorher mit Claude Code gebaut. Grok Build hat danach geprüft, ergänzt und veröffentlicht. Jeder Schritt steht unten, in der Reihenfolge der Arbeit.

## Schritt 1 — Sicherheitsprüfung

**Gefragt:** Gesamten Code und die ganze Git-Historie nach API-Keys durchsuchen (Mazed, Apify, Olostep, xAI/OpenAI/Anthropic, GitHub, Passwörter). Gefundene Keys nicht still löschen, sondern mit Anbieter, Datei, Commit und den ersten 4 Zeichen melden. Prüfen, dass Keys nur aus der Umgebung kommen, `.env` ignoriert wird und `.env.example` leere Platzhalter hat.

**Ergebnis:** Kein echter Schlüssel. Nico muss nichts rotieren.

Geprüft: `git log -p --all`, jeder Dateiinhalt aller 4 Commits auf `main` (`2f75b88`, `f253b63`, `9a5729d`, `757565e`), plus `python3 scripts/check-secrets.py` (grün). gitleaks und trufflehog sind hier nicht installiert.

Einziger Muster-Treffer: das Wort `API_KEY` mit dem Testwert `test…` in `tests/test_api.py`, seit Commit `2f75b88`. Das ist ein Passwort nur für den automatischen Test, kein Konto bei einem Anbieter.

`.env` ist in `.gitignore`. `.env.example` enthält leere Platzhalter für `TICKET_API_KEY`, `DASHBOARD_PASSWORD`, `APIFY_TOKEN`, `OLOSTEP_API_KEY` und `MAZED_API_KEY`. Die Skripte lesen diese Namen nur aus der Umgebung.

**Dateien:** `docs/GROK_BUILD.md`, `docs/PROJEKT.md` (Abschnitt 13).
