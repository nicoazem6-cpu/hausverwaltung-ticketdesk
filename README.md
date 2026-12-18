# Hausverwaltung Ticket Desk

**Problem.** Tenants report defects by phone, and property managers lose time typing tickets, finding the right trade
and chasing quotes. This app turns a voice agent's phone call into a structured ticket, routes it to the right
contractor, and drafts quote requests for bigger jobs, with a human releasing every outgoing request.

![Dashboard](docs/dashboard.png)

> **TODO before submission:** add a screenshot of a real call (Mazed transcript plus the resulting ticket) as
> `docs/real-call.png` and a link or file for the video of that call:
>
> - Screenshot: _(placeholder)_ `docs/real-call.png`
> - Video: _(placeholder)_ link here

## Architecture

```
Tenant (phone call)
      |
      v
Mazed voice agent  (prompt: mazed/agent-prompt.md, knowledge: mazed/knowledge/fehlercodes.txt)
      |   tool call "create ticket", JSON + photo URLs, header X-API-Key
      v
Webhook  POST /api/tickets   (this app, Python + SQLite)
      |
      +--> automatic routing by field "art"
      |       kleinreparatur / notfall   -> preferred contractor (Stammhandwerker) by trade and district
      |       groessere_arbeit           -> preferred contractor + two more firms, with a drafted quote request mail
      v
Dashboard (office staff): ticket list, emergencies on top, ticket detail, firm management
      |   click "Freigeben" on a drafted mail   -> marked as sent (no real e-mail is sent)
      v
Quote request to firms  ........  Tenant status page  /status/<secret token>  (link per ticket)
```

Key rules:

| `art` | Result |
|---|---|
| `kleinreparatur`, `notfall` | Assigned to the preferred contractor matching trade and district. Status "Firma beauftragt". Emergencies additionally need a contractor with on-call service. |
| `groessere_arbeit` | Preferred contractor assigned, plus two more firms of the same trade get a drafted quote request. Status becomes "Angebote angefragt" once a draft is released. |
| `bereits_geloest = true` | No automatic routing. Flagged for review. |

`dringlichkeit` (Notfall, dringend, normal) only affects display and sorting.

## Tools and what they are used for

| Tool | Purpose |
|---|---|
| Mazed | Voice video agent that talks to the tenant and calls the ticket tool. Files in `mazed/`. |
| Python 3 standard library + SQLite | The whole app. No packages to install, one database file. |
| [Apify](https://apify.com) Google Maps Scraper | `scripts/import-firms.py` collects contractor firms (Installateur, Elektriker, Glaser in Wien). |
| [Olostep](https://olostep.com) | `scripts/build-knowledge.py` scrapes manufacturer fault code pages into a text file for the agent. |
| Render | Hosting with a persistent disk (`render.yaml`). |

## Install and run locally

Requires Python 3.9 or newer.

```bash
git clone <this repo> && cd <this repo>
cp .env.example .env        # fill in the keys you have, all optional for a local run
python3 app.py              # then open http://localhost:8000
```

On first start the app creates `hausverwaltung.db` with five example firms and three example tickets
(set `SEED_DEMO=0` to skip them). Delete the file to start over.

## Demo script

With the app running:

```bash
python3 scripts/demo.py                  # or: python3 scripts/demo.py --url https://your-app.onrender.com
```

It sends three tickets to `POST /api/tickets`: a solved boiler with error code, a dripping siphon (tenant speaks
Turkish, small repair) and a damp patch (bigger job, preferred contractor plus two quote requests). Photos live in `demo/`
(placeholders, replace with real photos under the same names `therme`, `siphon`, `feuchtigkeit`).
It needs firms in the database, which the example data provides.

## Tests

```bash
python3 -m unittest discover -s tests
```

Covers routing (emergency, small repair, bigger job with two extra firms), rejected requests with missing required
fields, API key and dashboard password, the CSV import, the Apify and Olostep scripts (against a local fake server,
not the real services) and a scan that fails if a key is committed.

## Scripts

| Command | What it does |
|---|---|
| `python3 scripts/import-firms.py` | Fetches "Installateur Wien", "Elektriker Wien", "Glaser Wien" via the Apify API, writes `output/firms-apify.csv`, imports into the local database. For the online app upload that CSV on the page "CSV-Import". Options: `--limit`, `--ohne-kontakte`, `--csv-only`. |
| `python3 scripts/build-knowledge.py` | Fetches the pages listed in `mazed/knowledge-sources.txt` via Olostep, writes `mazed/knowledge/fehlercodes.txt`. Upload that file to Mazed. |
| `python3 scripts/check-secrets.py` | Fails if a key is in the code or `.env` is not ignored. Run before every push. |

## API

`POST /api/tickets`, JSON body. Required: `adresse`, `art` (`kleinreparatur`, `notfall`, `groessere_arbeit`).
Optional: `top`, `name`, `telefon`, `sprache`, `kategorie`, `gewerk`, `bezirk`, `dringlichkeit` (`Notfall`, `dringend`, `normal`),
`befund`, `geraet`, `fehlercode`, `pruefpunkte` (list of `{punkt, status}` with status `in Ordnung`, `auffällig`, `nicht erkennbar`),
`fotos` (list of http(s) URLs), `bereits_geloest`, `zusammenfassung`.
Send the secret in header `X-API-Key` (or `Authorization: Bearer ...`). Answers `201` with id, status, assigned firm,
number of drafts and the tenant status page URL, or `422` with a list of errors.

### `POST /api/find-contractor`

Called by the agent before the ticket. Input: `kategorie`, `adresse`, `dringlichkeit`, `art`. Output: `gefunden`, `firma`
(`name`, `telefon`, `notdienst`), `gewerk`, `rueckmeldung` (emergency: within 2 hours, urgent: today, normal: within 2 working days), `hinweis`.
If no preferred contractor fits, it answers `gefunden: false` with the reason. It uses the same selection code as the ticket routing,
so `create_ticket` with the same input assigns exactly that firm. Tool definition: `mazed/tool-find-contractor.json`.
An emergency (`dringlichkeit` = Notfall) always goes straight to a preferred contractor with on-call service, whatever `art` says.

## Configuration (`.env` locally, environment variables on the host)

| Variable | Meaning |
|---|---|
| `TICKET_API_KEY` | Secret Mazed must send. Empty means the endpoint is open. |
| `DASHBOARD_PASSWORD` | Password for the dashboard (any user name). Empty means no password. |
| `APIFY_TOKEN`, `OLOSTEP_API_KEY` | For the two scripts. |
| `DB_PATH`, `HOST`, `PORT`, `SEED_DEMO`, `VERWALTUNG_NAME`, `APP_URL` | See `.env.example` and `app.py`. |

## Deploy

`render.yaml` describes a Render web service on the **free plan** (region Frankfurt). Create it via Render "New, Blueprint"
and enter `TICKET_API_KEY` and `DASHBOARD_PASSWORD` when asked. Step by step guide: `docs/DEPLOY-RENDER.md`.
The free plan has no persistent disk: the database is empty after every spin-down, restart or deploy, so the example data is loaded
automatically on start (`SEED_DEMO=1`). The service sleeps after 15 minutes without requests, the first request afterwards takes about a minute.

## Known limits

- No e-mail is ever sent. "Freigeben" only marks a draft as sent. Contractors are not notified of an assignment.
- District matching assumes Vienna postal codes (1010 to 1230) or district numbers.
- Imported firms are never preferred contractors and have no on-call flag until set by hand.
- The tenant status page is German only.
- The Apify and Olostep scripts were tested against a fake server only, not against the real services.
