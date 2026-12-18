# Ticket aus dem Transkript (Mazed Block "API call")

Mazed kann die vom Agenten erfassten Werte nicht einzeln an unsere API übergeben. Deshalb schickt ihr das Transkript des Calls, die App liest die Felder mit einem Sprachmodell heraus.

## Variante A: automatisch aus Mazed (falls ein Block das Transkript liefert)

API-call-Block:
- Methode: POST
- URL: `https://<APP-ADRESSE>/api/tickets/from-transcript`
- Header `X-API-Key`: Wert von TICKET_API_KEY (nur in Mazed eintragen, nie ins Repo)
- Header `Content-Type`: `application/json`
- Body: `{"transkript": "@{<VARIABLE MIT DEM TRANSKRIPT>}"}`

Welche Mazed-Variable das Transkript enthält, steht nicht in diesem Repo. Das muss in Mazed nachgesehen werden. Die App nimmt auch kaputtes JSON (Anführungszeichen im Text) und reinen Text an. Antwort: 201 mit `id`, `zugewiesene_firma`, `statusseite` und `bitte_pruefen` (Feldnamen, bei denen das Modell unsicher war). Fehler: 401 Schlüssel, 422 leeres Transkript, 502 Sprachmodell nicht erreichbar oder abgelehnt, 503 Sprachmodell nicht eingerichtet.

## Variante B: von Hand im Dashboard

Seite "Gespräch übernehmen": Transkript einfügen, "Auslesen", Angaben prüfen (unsichere sind markiert), "Ticket anlegen".

## Voraussetzung auf dem Server

`LLM_API_KEY`, `LLM_MODEL` und ggf. `LLM_BASE_URL` als Umgebungsvariablen. Siehe `.env.example`. Das Transkript enthält personenbezogene Daten und geht an den Anbieter dieses Sprachmodells.
