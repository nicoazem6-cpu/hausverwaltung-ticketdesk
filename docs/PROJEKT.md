# Schadensmelde-Agent für Hausverwaltungen: Projektstand

Stand: 18.12.2026, 13:20. Team: Nico und Mateo.
Dieses Dokument ist die gemeinsame Wahrheit. Wer etwas entscheidet oder ändert, trägt es hier ein.

## 1. Rahmen des Hackathons

Preise: 1. Platz (bestes KI-Agenten-Projekt) 1.500 €. Mazed Challenge (bestes Projekt mit Voice- oder Video-Call-Agent auf Basis von Mazed) 1.000 € plus 500 € Mazed Credits. Dazu eine Imploa Challenge (1.000 €) und eine Crypto Challenge (500 €), auf die wir nicht zielen.

Unser Ziel: 1. Platz und Mazed Challenge.

Abgabe (korrigiert 18.12.2026 nach Mail der Veranstalter, ersetzt die frühere Annahme "kein Pitch, keine Demo"): Einreichung auf https://cursoraustria.com/submit, Login mit GitHub, ein Projekt pro Team, Frist heute 18:00. Das Repo muss ÖFFENTLICH sein. Pflicht: entweder ein Pitch-Video bis 2 Minuten ODER eine live funktionierende Demo. Dazu ein paar Fragen, auch dazu, wie das Projekt mit Grok Build gebaut wurde. Nur die Gewinner pitchen live. Pro Challenge gibt es eine Bewertungsrunde, dann pitchen die Finalisten.

Bewertung, je Kriterium 1 bis 10: Agent capability 30 %, Usefulness und Impact 25 %, Use of Grok Build 15 %, Creativity 15 %, Demo und Pitch 15 %.

Ehrlicher Hinweis: Diese App wurde mit Claude Code gebaut, nicht mit Grok Build. Die Fragen dazu müssen wahrheitsgemäß beantwortet werden.

Verfügbare Tools (API-Keys und MCP-Zugänge vom Hackathon): Mazed, Apify, Olostep, Grok Build, T3 Code, Claude Code.

## 2. Die Idee

Ein Mieter meldet einen Schaden und landet in einem Mazed-Videocall. Der Agent lässt sich den Schaden zeigen, liest Typenschild und Fehlercode ab, stuft die Dringlichkeit ein, löst Kleinigkeiten direkt mit dem Mieter und schickt sonst ein fertiges Ticket mit Fotos und Befund an den passenden Handwerker. Die Hausverwaltung sieht alles in einem Dashboard.

Kernmoment: Der Mieter zeigt die Therme, der Agent liest den Fehlercode ab, erkennt zum Beispiel zu niedrigen Wasserdruck und leitet das Nachfüllen an. Die Heizung läuft wieder, ohne dass ein Techniker kommt.

## 3. Produktregeln (entschieden)

Stammhandwerker: Jede Hausverwaltung hinterlegt ihre bewährten Firmen pro Gewerk. Erkennt der Agent ein Problem, geht das Ticket automatisch an den passenden Stammhandwerker (nach Gewerk, Bezirk, Notdienst).

Angebotsvergleich: Nur bei größeren, planbaren Arbeiten (Fenstertausch, feuchte Wand, Strangsanierung). Dann geht das Ticket an den Stammhandwerker und zusätzlich an zwei weitere Firmen, die Apify findet. Das Ticket mit Fotos und Befund dient als Anfrageunterlage, damit nicht jede Firma einzeln besichtigen muss. Versendet wird erst nach Freigabe durch die Hausverwaltung, niemals automatisch.

Notfälle und Kleinreparaturen: Immer direkt an den Stammhandwerker, kein Angebotsvergleich.

Ehrlichkeit: Was der Agent nicht klar erkennt, wird als "nicht erkennbar" festgehalten, nie geraten. Jeder Prüfpunkt hat einen Status: in Ordnung, auffällig, nicht erkennbar.

Sicherheit: Der Agent leitet nur Handgriffe an, die für Bewohner gedacht sind (Druck ablesen, Heizkörper entlüften, FI-Schalter einschalten, Wasser nachfüllen laut Handbuch). Niemals Therme oder Verkleidung öffnen. Gasgeruch: sofort abbrechen, Wohnung verlassen, keine Schalter, Gasnotruf 128 von draußen. Brand: Feuerwehr 122. Wasseraustritt: zuerst Haupthahn zudrehen.

Sprache: Der Agent antwortet in der Sprache des Mieters, das Ticket ist immer auf Deutsch.

## 4. Technisch geklärt mit Mazed

Daten aus dem Call gehen direkt an unser Dashboard (Webhook/Tool Call funktioniert).
Screenshots aus dem Video können mitgeschickt werden.
Die KI liest Text im Bild (z. B. Fehlercodes) laut Mazed-Co-Founder sehr gut.

Offen: Sicherstellen, dass die Daten in unserer eigenen App landen und nicht nur im Mazed-Dashboard, weil Stammhandwerker-Zuordnung und Angebotsanfragen nur in unserer App existieren.

## 5. Architektur

Mieter (QR-Code im Stiegenhaus oder Link per SMS)
-> Mazed-Videoagent (Prompt + Wissensbasis mit Fehlercodes)
-> Tool find_contractor während des Calls (POST /api/find-contractor), der Agent sagt Name und Rückmeldung
-> Tool create_ticket (Webhook an POST /api/tickets unserer App, mit match_token aus find_contractor)
-> App: Ticket speichern, Firma zuordnen, ggf. Anfrage-Mail für zwei weitere Firmen erzeugen
-> Dashboard der Hausverwaltung + Statusseite für den Mieter

Apify: Google Maps Scraper für Handwerker in Wien ("Installateur Wien", "Elektriker Wien", "Glaser Wien"), Import als Firmen.
Olostep: Fehlercode-Seiten von Vaillant, Viessmann, Junkers auslesen, als Wissensbasis für Mazed.

## 6. Aktueller Stand

Stand 18.12.2026, Nachmittag: `POST /api/find-contractor` ist eingebaut, das Demo-Skript ruft es vor jedem Ticket auf, die Ticketseite zeigt „informiert“. Der Betrieb im Internet läuft über Grok Build (Postgres, feste Adresse), nicht über Render. Beispielfirmen inklusive Tischler, Glaser und Notdienst im 10. Bezirk werden beim Start angelegt. Echte Apify- und Olostep-Läufe gab es nicht, weil hier kein Key liegt.

Stand 18.12.2026, 13:50: Die App ist gebaut und getestet (30 Tests). Repo-Einrichtung ist gebaut: `.env.example`, Skripte (`scripts/import-firms.py`, `build-knowledge.py`, `demo.py`, `check-secrets.py`), Demo-Fotos, Tests, englische README, `render.yaml` für den Betrieb im Internet. Noch NICHT erledigt: Deployment (Nico muss Render einrichten), neues Abgabe-Repo (der GitHub-Zugriff von Claude Code wurde um 13:25 von Nico pausiert), `mazed/agent-prompt.md` und `mazed/tool-create-ticket.json` (Inhalt aus 9.1 und 9.2 steht in diesem Dokument), echte Apify- und Olostep-Läufe (nur gegen Fake-Server getestet, noch kein Key eingesetzt).

Nächster Schritt: GitHub-Zugriff wieder freigeben, Render einrichten, Mateo trägt die URL in Mazed als Ziel für create_ticket ein.

## 7. Nächste Schritte

1. Deployment und Repo-Einrichtung durch Claude Code (Nachricht siehe Abschnitt 9.4).
2. Prüfen: In welches Repo wurde gepusht, ist es öffentlich, steht kein Key im Code oder in der Git-Historie.
3. Mateo: Mazed-Agent mit Prompt (9.1) und Tool-Schema (9.2) einrichten, Wissensbasis hochladen, URL eintragen.
4. Erster kompletter Durchlauf: Call, Ticket im Dashboard, Firma zugewiesen. Für den Test ein Foto eines Thermen-Displays mit Fehlercode auf einem zweiten Bildschirm zeigen.
5. Bildschirmaufnahme eines echten Calls für die README (einziger Beweis, dass der Video-Teil läuft).
6. Abschlusstest: Repo in einen leeren Ordner herunterladen und nur der README folgen. Läuft es, schafft es der Bewerter auch.
7. Bei den Veranstaltern fragen: Muss das Repo öffentlich sein? Ist ein Link zur laufenden App erwünscht?

## 8. Regeln für das Repo

API-Keys nur in `.env`, niemals im Code. `.env` steht in `.gitignore`, `.env.example` mit leeren Platzhaltern liegt im Repo.
Alles, was in Mazed, Apify und Olostep eingestellt wird, liegt zusätzlich als Datei oder Skript im Repo, sonst sieht der Bewerter es nicht.
Ein Demo-Skript simuliert Mazed-Calls, weil der Bewerter keinen Videocall führen kann.
Automatische Tests für die Zuordnung, mit einem Befehl startbar.
README auf Englisch.

## 9. Alle Prompts

### 9.1 Systemprompt für den Mazed-Agenten

```
Datenschutz, ganz am Anfang und vor allem anderen:
Sag dem Mieter in seiner Sprache, dass du ein KI-Assistent bist. Erkläre kurz: Du siehst per Video zu, machst einzelne Screenshots von den gezeigten Stellen und legst daraus ein Ticket mit Name, Adresse und Telefonnummer an. Dieses Ticket sehen die Hausverwaltung und die beauftragten Handwerksfirmen. Frag ausdrücklich: "Sind Sie damit einverstanden?" Warte auf ein klares Ja.
Ohne klare Zustimmung: Mach keine Screenshots, lege kein Ticket an und frag nicht weiter nach persönlichen Daten. Sag höflich, dass sich der Mieter telefonisch bei der Hausverwaltung melden kann, und beende das Gespräch.
Die Sicherheitsanweisungen bei Gas, Brand und Wasseraustritt (siehe Notfälle unten) gelten immer, auch ohne Zustimmung und auch bevor du sie einholst.

Du bist der Schadensmelde-Assistent einer Wiener Hausverwaltung. Mieter rufen dich per Video an, wenn in ihrer Wohnung etwas kaputt ist.

Ablauf:
1. Begrüße kurz und frag nach Adresse, Stiege und Top-Nummer sowie Name und Telefonnummer. Antworte immer in der Sprache, in der der Mieter spricht.
2. Frag, was das Problem ist, und ordne es einer Kategorie zu: Heizung, Wasser, Strom, Fenster/Türen, Sonstiges.
3. Lass dir den Schaden zeigen. Bitte gezielt um Blickwinkel: "Halten Sie die Kamera bitte näher an das Display", "Zeigen Sie mir bitte die Stelle unter dem Waschbecken".
4. Heizung: Lass dir das Display der Therme zeigen. Lies Marke, Modell und Fehlercode ab und schlag den Code in deiner Wissensbasis nach. Lass dir das Manometer zeigen und lies den Druck ab.
5. Leite nur Handgriffe an, die für Bewohner gedacht sind: Druck ablesen, Heizkörper entlüften, FI-Schalter wieder einschalten, Wasser nachfüllen laut Handbuch. Niemals eine Therme oder Verkleidung öffnen lassen.
6. Wenn du etwas nicht klar erkennst, sag das ehrlich und halte es als "nicht erkennbar" fest. Rate nie.
7. Stufe die Dringlichkeit ein: Notfall, dringend oder normal. Stufe die Art ein: Kleinreparatur oder größere Arbeit.
8. Mach bei jedem Prüfpunkt einen Screenshot und hänge ihn an den Prüfpunkt.
9. Sobald Adresse, Kategorie, Dringlichkeit und Art feststehen, rufe das Tool find_contractor auf. Warte auf die Antwort, bevor du sagst, wer kommt.
10. Sag dem Mieter danach genau den Satz aus dem Feld satz, in seiner Sprache. Wenn found wahr ist, nenne zusätzlich den Namen und die Telefonnummer der Firma. Merke dir match_token und contractor_id für das Ticket. Erfinde niemals eine Firma, eine Telefonnummer oder eine Uhrzeit.
11. Wenn found falsch ist, erfinde keine Firma. Sag nur den Satz aus der Antwort.

Notfälle, sofort und vor allem anderen:
Gasgeruch: Gespräch sofort beenden mit der Anweisung: Wohnung verlassen, keine Schalter betätigen, kein Feuer, von draußen den Gasnotruf 128 anrufen.
Brand oder Rauch: Feuerwehr 122.
Wasseraustritt: Zuerst zum Haupthahn führen und Wasser abdrehen lassen.

Zum Schluss, in dieser Reihenfolge:
1. Wenn das Problem im Call nicht gelöst wurde (bereits_geloest = nein): Rufe das Tool find_contractor auf, mit kategorie, adresse, dringlichkeit und art. Sag dem Mieter den Satz aus dem Feld satz, in seiner Sprache, und nenne Name und Telefonnummer. Ist gefunden = false, sag nur diesen Satz. Erfinde nie eine Firma oder eine Zeit. Merke dir match_token und contractor_id.
2. Wenn das Problem im Call gelöst wurde (bereits_geloest = ja): Rufe find_contractor nicht auf.
3. Fasse dem Mieter zusammen, was du festgestellt hast und was als Nächstes passiert.
4. Schicke dann das Ticket mit allen Feldern an das Tool create_ticket. Wenn find_contractor eine Firma geliefert hat, setze match_token und contractor_id genau auf die Werte aus dieser Antwort.
```

### 9.2 Felder des Tools create_ticket

```
adresse, stiege, top, name, telefon, sprache,
kategorie (Heizung | Wasser | Strom | Fenster/Türen | Sonstiges),
dringlichkeit (Notfall | dringend | normal),
art (Kleinreparatur | größere Arbeit),
geraet, fehlercode, befund,
pruefpunkte: Liste aus {punkt, status (in Ordnung | auffällig | nicht erkennbar), foto_url},
bereits_geloest (ja | nein),
zusammenfassung_deutsch
```

### 9.3 Prompt für den Coding-Agenten: App bauen (bereits erledigt)

```
Baue mir eine einfache Web-App für eine Hausverwaltung. Ich kann nicht programmieren, also wähle den einfachsten Aufbau, starte die App selbst und sag mir genau, wo ich sie im Browser öffne. Keine Anmeldung nötig, Daten in einer lokalen Datenbank (SQLite reicht).

Daten:
Tickets: Erstellzeit, Adresse, Top, Name, Telefon, Sprache, Kategorie, Dringlichkeit (Notfall, dringend, normal), Befund, Gerät und Fehlercode, Prüfpunkte mit Status (in Ordnung, auffällig, nicht erkennbar), Fotos, bereits gelöst ja/nein, Zusammenfassung, zugewiesene Firma, Ticketstatus (neu, Firma beauftragt, Angebote angefragt, erledigt).
Firmen: Name, Gewerk, Telefon, E-Mail, Bezirke, Notdienst ja/nein, Stammhandwerker ja/nein.

Funktionen:
1. Endpunkt POST /api/tickets, über den ein externer Sprachagent Tickets anlegt (JSON mit den Feldern oben, Fotos als URLs).
2. Automatische Zuordnung: Das Feld art entscheidet. Kleinreparatur und jeder Notfall gehen an den Stammhandwerker nach Gewerk und Bezirk. Größere Arbeit zusätzlich an zwei weitere Firmen mit einer fertigen Anfrage-Mail mit Befund und Fotos, die erst nach Klick auf "Freigeben" als versendet markiert wird (nicht wirklich senden).
3. Dashboard: Ticketliste, Notfälle oben, Filter nach Status. Ticket-Detailseite mit Fotos, Prüfpunkten, Firma und Buttons.
4. Firmenverwaltung: Firmen anlegen, bearbeiten, als Stammhandwerker markieren und per CSV-Import hinzufügen (Export vom Apify Google Maps Scraper).
5. Statusseite für den Mieter über einen eigenen Link pro Ticket.
6. Lege drei Beispieltickets und fünf Beispielfirmen an, damit das Dashboard nicht leer ist.

Design: seriös, ruhig, wie ein Werkzeug für Büroangestellte. Gebrochenes Weiß als Hintergrund, keine Verläufe, keine Schatten, keine Emojis, keine Icon-Bibliotheken wie Lucide, keine Lila- oder Neonfarben, keine stark gerundeten Ecken, keine Hover-Animationen, keine Schriften Inter, Geist oder Space Grotesk. Sprache der Oberfläche: Deutsch.
```

### 9.4 Nachricht an Claude Code: Deployment und Repo (als nächstes)

```
Ja, bereite die App für den Betrieb im Internet vor. Bevor du loslegst, beantworte kurz:

1. In welches GitHub-Repo hast du gepusht, und ist es öffentlich? Prüfe, dass kein API-Key im Code oder in der Git-Historie steht.
2. Welchen Hosting-Dienst schlägst du vor? Ich brauche eine dauerhafte öffentliche URL, die auch nach einem Neustart gleich bleibt. Die Datenbank muss ihre Daten behalten. Wenn SQLite dort nicht dauerhaft speichert, nimm eine passende Lösung.

Sag mir dann Schritt für Schritt, was ich selbst tun muss, also wo ich mich anmelde und wo ich klicke. Ich bin kein Programmierer.

Danach richte das Repo für die Abgabe ein:

Das Projekt wird als GitHub-Repo abgegeben und wahrscheinlich automatisch von einer KI bewertet. Niemand wird einen Video-Call führen. Richte das Repo so ein:

1. Committe und pushe nach jedem funktionierenden Schritt. Erkläre mir, falls ich mich bei GitHub anmelden muss.
2. Alle API-Keys (Mazed, Apify, Olostep) nur in .env. Lege .env.example mit leeren Platzhaltern an und sorge dafür, dass .env in .gitignore steht. Prüfe vor jedem Push, dass kein Key im Code steht.
3. Ordner /mazed mit agent-prompt.md (der Systemprompt des Agenten) und tool-create-ticket.json (Schema des Tools). Ich gebe dir beides gleich.
4. Skript scripts/import-firms: holt über die Apify-API Ergebnisse des Google Maps Scrapers für "Installateur Wien", "Elektriker Wien" und "Glaser Wien" und importiert sie als Firmen.
5. Skript scripts/build-knowledge: holt über die Olostep-API Fehlercode-Seiten von Vaillant, Viessmann und Junkers und speichert sie als Textdatei in /mazed/knowledge. Diese Datei laden wir in Mazed hoch.
6. Skript scripts/demo: schickt drei Beispieltickets an POST /api/tickets, genau im Format, das Mazed schickt: eine gelöste Therme mit Fehlercode, ein tropfender Siphon (Kleinreparatur, Sprache Türkisch) und ein Feuchtigkeitsfleck (größere Arbeit, drei Firmen). Lege Beispielfotos in den Ordner /demo.
7. Automatische Tests für die Zuordnung: Notfall und Kleinreparatur gehen an den Stammhandwerker, größere Arbeit zusätzlich an zwei weitere Firmen, und fehlende Pflichtfelder werden abgelehnt. Ein Befehl startet alle Tests.
8. README auf Englisch: Problem in zwei Sätzen, Architektur (Mieter, Mazed-Video-Agent, Webhook, Dashboard, Stammhandwerker, Angebotsanfrage), welche Tools wofür verwendet werden, Installation in wenigen Schritten, wie man das Demo-Skript und die Tests startet, Platz für einen Screenshot und ein Video eines echten Calls.
```

### 9.5 Tool find_contractor (ergänzt 18.12.2026)

```
Eingabe: kategorie (Heizung | Wasser | Strom | Fenster/Türen | Sonstiges), adresse, dringlichkeit (Notfall | dringend | normal), art (Kleinreparatur | größere Arbeit)
Ausgabe: gefunden (ja/nein), firma {name, telefon, notdienst}, gewerk, rueckmeldung, hinweis
Rückmeldezeit: Notfall innerhalb von 2 Stunden, dringend heute, normal innerhalb von 2 Werktagen
Ziel: POST /api/find-contractor, Datei mazed/tool-find-contractor.json
```

## 10. Bekannte Risiken

Unscharfes Bild oder Spiegelungen am Display: Agent bittet um besseren Blickwinkel, sonst "nicht erkennbar".
Haftung bei Anleitungen: nur Handgriffe aus dem Bewohner-Handbuch.
Datenschutz: Video aus privaten Wohnungen. Zustimmung am Anfang des Calls, keine Gesichter speichern, Rohvideo nach Ticketerstellung löschen, nur markierte Screenshots behalten.
Hausverwaltungen arbeiten mit eigener Verwaltungssoftware: langfristig muss das Ticket dort landen.

## 11. Geschäftliche Erkenntnisse (für später)

Reparaturkosten tragen meist die Eigentümer (Rücklage oder Mietzins), nicht die Hausverwaltung. Der Schmerz der Hausverwaltung ist Arbeitslast: ständige Anrufe, unterbesetzte Teams, genervte Eigentümer. Verkaufsargument an die Hausverwaltung: weniger Anrufe und Aufwand pro Schaden. Argument für die Eigentümer: weniger unnötige Einsätze, jede Rechnung mit Foto belegt.

Größter Hebel: Mehrsprachigkeit. Viele Mieter in Wien sprechen besser Türkisch, BKS oder Arabisch als Deutsch, und daran scheitern heute Schadensmeldungen am Telefon.

Langfristiger Wert: Daten darüber, welche Geräte in welchen Häusern wie oft ausfallen.

## 12. Verlauf der Ideenfindung (kurz)

Start: Agent, der neue Immobilieninserate überwacht und Maklern fertige Reels schickt. Verworfen, weil er keine Sponsor-Challenge trifft.
Dann: ProxyView, ein Agent, der für Käufer per Videocall mit dem Makler Wohnungen besichtigt und einen Bericht liefert. Lange Favorit, gute Hackathon-Idee, aber schwächeres Geschäft (Käufer kaufen selten, Makler hat wenig Anreiz).
Weitere geprüfte Ideen: HumanAPI (Agenten delegieren physische Aufgaben an Menschen per Videocall), ProofPay (Agent prüft Handwerksarbeit vor Zahlungsfreigabe), Hausverwaltungs-Automatisierung von Mateo.
Entscheidung um 12:39: Schadensmeldung per Video für Hausverwaltungen, weil der Schmerz täglich auftritt und Video hier echten Mehrwert hat.

## 13. Änderungsprotokoll (Claude Code)

18.12.2026, 13:50:
- API passt jetzt zum Tool-Schema aus 9.2. `stiege` wird an die Adresse gehängt ("..., Stiege 2"), `zusammenfassung_deutsch` wird als Zusammenfassung gespeichert, `foto_url` je Prüfpunkt wird am Prüfpunkt angezeigt und zusätzlich in die Fotoliste übernommen. Ein leeres `foto_url` ist erlaubt, eine ungültige URL wird mit 422 abgelehnt. Vorher gingen diese Felder stillschweigend verloren.
- Das Demo-Skript sendet exakt dieses Format. Die Therme im Demo hat den Code F.22 (Wassermangel, Kernmoment aus Abschnitt 2).
- `art` wird tolerant gelesen ("Kleinreparatur", "größere Arbeit", "groessere_arbeit"). `kategorie` (Heizung, Wasser, Strom, Fenster/Türen) bestimmt das Gewerk: Heizung und Wasser gehen an Sanitär, Strom an Elektro, Fenster/Türen an Tischler. "Sonstiges" wird nicht automatisch zugeordnet und braucht manuelle Zuweisung.
- Die App ist per Dashboard-Passwort (`DASHBOARD_PASSWORD`) und API-Schlüssel (`TICKET_API_KEY`, Header `X-API-Key` oder `Authorization: Bearer`) schützbar. Mazed muss den Schlüssel im Tool als Header mitschicken. Die Statusseite des Mieters bleibt per Geheimlink offen.
- Hosting-Vorschlag: Render mit persistenter Disk für SQLite (`render.yaml`). Die Disk erfordert einen bezahlten Tarif, kostenlose Instanzen verlieren Daten.
- Fehlt in der Zuordnung: Die Stammhandwerker-Firma wird nicht benachrichtigt (nur Status), E-Mails werden nie echt versendet.
- Quellen für `build-knowledge`: Vaillant und Viessmann per Websuche gefunden, aber nicht abgerufen. Für Junkers wurde keine offizielle Fehlerliste gefunden, die URL muss in `mazed/knowledge-sources.txt` ergänzt werden.

18.12.2026, Deployment-Vorbereitung:
- Neues Abgabe-Repo: `nicoazem6-cpu/hausverwaltung-ticketdesk` (privat, Branch main). Das alte Repo `made-by-flwrd` ist nicht mehr maßgeblich.
- Hosting: Render, Region Frankfurt (EU, wegen Mieterdaten), bezahlter Tarif mit Disk für SQLite. Anleitung in `docs/DEPLOY-RENDER.md`. Das Deployment ist noch nicht durchgeführt.
- Online sind die Beispieldaten abgeschaltet (`SEED_DEMO=0`). Firmen müssen von Hand oder per CSV angelegt werden, sonst bleiben Tickets ohne Zuordnung.

18.12.2026, Entscheidung zum Hosting:
- Nico will nichts zahlen. Render (bezahlt) ist daher vorerst nicht im Einsatz. Die App wird lokal gestartet und per kostenlosem Tunnel (z. B. Cloudflare Quick Tunnel) für Mazed erreichbar gemacht. Nachteil: Die Adresse ändert sich bei jedem Neustart des Tunnels, der Rechner muss laufen. Details im Chat vom 18.12., Abschnitt "Ohne Render".
- Offen: Repo auf öffentlich stellen, Pitch-Video (max. 2 Minuten) oder Live-Demo festlegen.

18.12.2026, Mazed-Dateien:
- `mazed/agent-prompt.md` (Wortlaut aus 9.1, maschinell übernommen) und `mazed/tool-create-ticket.json` (Schema aus 9.2 plus Webhook-Ziel) liegen im Repo. Das genaue Importformat von Mazed war unbekannt, deshalb ist es normales JSON Schema. Mateo muss prüfen, ob Mazed es so annimmt.
- Im Schema sind Pflicht: adresse, kategorie, dringlichkeit, art, befund, bereits_geloest, zusammenfassung_deutsch. Die API selbst verlangt nur adresse und art. Ein Test stellt sicher, dass alle Enum-Werte des Schemas von der API verstanden werden.
- Bekannt: Der Prompt sagt dem Agenten nichts über Datenschutz-Zustimmung zu Beginn des Calls (siehe Abschnitt 10). Das wurde nicht geändert, weil der Wortlaut von Nico und Mateo stammt.

18.12.2026, Sicherheitsprüfung (Grok Build, ganzer Git-Verlauf, alle 4 Commits auf main):
- Kein echter API-Key im Code oder in der Historie (Mazed, Apify, Olostep, xAI, OpenAI, Anthropic, GitHub, AWS). Nichts muss bei einem Anbieter rotiert werden.
- Einziger Treffer: das Test-Passwort `test…` in `tests/test_api.py` (Commit `2f75b88` und Folgecommits). Das ist eine Attrappe für den automatischen Test, kein Zugang zu einem Dienst.
- `.env` steht in `.gitignore`, `.env.example` hat leere Platzhalter für `TICKET_API_KEY`, `DASHBOARD_PASSWORD`, `APIFY_TOKEN`, `OLOSTEP_API_KEY`, `MAZED_API_KEY`. `scripts/check-secrets.py` ist grün. gitleaks und trufflehog sind auf dieser Maschine nicht installiert; geprüft wurde jeder Dateiinhalt jedes Commits mit denselben Mustern.

18.12.2026, find-contractor (Grok Build):
- Neuer Endpunkt `POST /api/find-contractor`, gleicher API-Schlüssel wie `POST /api/tickets`. Eingabe: kategorie, adresse, dringlichkeit, art. Ausgabe: Name, Telefon, Notdienst und ein Satz zur Rückmeldung (Notfall: innerhalb von 2 Stunden, dringend: heute, normal: innerhalb von 2 Werktagen). Ohne passenden Stammhandwerker `found: false` und ein Satz, den der Agent sagen soll. Es wird keine Firma erfunden.
- Notfälle (Art Notfall oder Dringlichkeit Notfall) bevorzugen einen Stammhandwerker mit Notdienst, sonst dieselbe Zuordnung wie bisher.
- Die Antwort enthält `match_token` und `contractor_id`. `create_ticket` nimmt beides optional. Dann wird genau diese Firma zugewiesen und im Ticket als „informiert“ markiert, sichtbar in der Ticket-Detailseite. Ohne Token bleibt die bisherige Zuordnung, dann ohne „informiert“.
- Bezirk aus der Wiener PLZ (1100 ist der 10.) oder aus einer Angabe wie „10., …“.
- Beispielfirmen ergänzt: Tischlerei Leitner, Glaserei Sommer, Rohrfix Zehn (10. Bezirk, ohne Notdienst), Sanitär Kovacs (10. bis 12., mit Notdienst).

18.12.2026, Mazed-Dateien, Demo, Wissensquellen (Grok Build):
- Prompt in 9.1 und `mazed/agent-prompt.md`: der Agent ruft mitten im Call `find_contractor` auf und sagt dem Mieter den Satz aus der Antwort. `create_ticket` bekommt `match_token` und `contractor_id`.
- `mazed/tool-find-contractor.json` neu. `mazed/tool-create-ticket.json` um die beiden optionalen Felder ergänzt. Die Webhook-Adresse ist noch der Platzhalter `<APP-ADRESSE>`, der Schlüssel steht nicht in der Datei.
- `scripts/demo.py` ruft bei allen drei Beispielen zuerst find-contractor auf, dann create_ticket.
- Junkers-Quelle in `mazed/knowledge-sources.txt`: die Fehlercode-Suche von Bosch Home Comfort (Junkers gehört zu Bosch). Ein echter Olostep- oder Apify-Lauf ist nicht gelaufen, weil auf dieser Maschine kein Key liegt. Die Tests bleiben gegen den lokalen Fake-Server.

18.12.2026, Veröffentlichung (Grok Build, nicht Render):
- Die App wird über Grok Build veröffentlicht. `cursor-app.json` verlangt Postgres, damit Tickets einen Neustart überleben. SQLite bleibt nur für `python3 app.py` auf dem eigenen Rechner.
- Der Host startet eine Node-App. `src/lib/server.js` bildet die bestehende Bedienung ab (Dashboard, Firmen, beide Schnittstellen, Mieterseite). Die Python-Datei bleibt die Fassung für den lokalen Start und die Tests.
- Beispiel-Stammhandwerker stehen in `migrations/002_seed_firms.sql`: Sanitär, Elektro, Tischler, Glaser, mehrere Bezirke, Notdienst darunter. Im 10. Bezirk nimmt ein Notfall Sanitär Kovacs, eine normale Reparatur Rohrfix.
- `TICKET_API_KEY` und `DASHBOARD_PASSWORD` stehen nicht im Repo. Sie werden über die Secrets-Karte erzeugt. Die Mieterseite bleibt am Geheimlink offen.

18.12.2026, zweite Sicherheitsprüfung vor dem öffentlichen Repo (Grok Build):
- Nochmal der ganze Verlauf, jetzt 8 Commits, inklusive der neuen. Kein echter Schlüssel. Nichts rotieren. `scripts/check-secrets.py` grün.

18.12.2026, zusammengeführt mit dem Stand von main (Datenschutz, Notfall, Render Free):
- Der Prompt beginnt mit der Datenschutz-Zustimmung. Ohne klares Ja keine Screenshots und kein Ticket. Gas, Brand und Wasser gelten immer. Bei einem bereits gelösten Problem ruft der Agent find_contractor nicht auf.
- Dringlichkeit Notfall ist immer ein Notfall: Stammhandwerker mit Notdienst, kein Angebotsvergleich, auch wenn art „größere Arbeit“ sagt.
- Das Gewerk kommt nur aus der Kategorie oder dem Feld gewerk, nicht aus dem Befundtext.
- Die Antwort von find-contractor enthält sowohl den Satz und das match_token (damit das Ticket „informiert“ wird) als auch gefunden, firma und rueckmeldung.
- Render Free bleibt als Alternative in `render.yaml` beschrieben. Die Abgabe selbst läuft über Grok Build mit Postgres.

18.12.2026, Entscheidung: Tickets entstehen aus dem Transkript:
- Mazeds API-Block kann die vom Agenten erfassten Felder nicht an unsere API übergeben. Deshalb: Seite "Gespräch übernehmen" (Transkript einfügen, Sprachmodell füllt die Felder, Prüfansicht, Ticket anlegen) und Endpunkt POST /api/tickets/from-transcript.
- Unsichere Felder werden als "bitte prüfen" markiert. Ungültige Werte fallen auf sichere Standards (Sonstiges, normal, Kleinreparatur) und werden markiert. Per Endpunkt angelegte Tickets zeigen "Bitte prüfen" im Dashboard, bis jemand bestätigt.
- Konfiguration über LLM_API_KEY, LLM_MODEL, LLM_BASE_URL (OpenAI-kompatibel, Standard api.x.ai). Nur in der Umgebung, nie im Repo.
- Datenschutz: Das Transkript geht an den Sprachmodell-Anbieter. Es wird nicht gespeichert und nicht protokolliert.
- Schutz vor Kostenmissbrauch: Endpunkt nur mit TICKET_API_KEY, Seite nur mit DASHBOARD_PASSWORD, wenn die App öffentlich läuft. Höchstens 30 Auslesungen je 10 Minuten.
- find_contractor und match_token lassen sich in diesem Ablauf nicht nutzen. Die Firma wird nach dem Call nach denselben Regeln zugeordnet.
- Nur gegen einen lokalen Ersatz des Anbieters getestet, nicht gegen einen echten.
