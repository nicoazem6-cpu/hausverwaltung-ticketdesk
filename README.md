# Hausverwaltung Ticket Desk

Tenants in Vienna report damage by phone, often not in German, and the property manager spends the call finding the right contractor. This app lets a video agent take the report, name the contractor who will come, and file a ticket the office can release as a quote request.

The first version of the app was built with Claude Code. Grok Build then added the mid-call contractor lookup, the tests around it, the Mazed tool files, and the public deployment with a database that keeps its data.

## Architecture

```mermaid
flowchart TD
  tenant[Tenant]
  mazed[Mazed video agent]
  findTool[find-contractor]
  createTool[create-ticket]
  desk[Ticket desk]
  dash[Dashboard]
  stamm[Stammhandwerker]
  quotes[Quote request to two more firms]

  tenant --> mazed
  mazed --> findTool
  findTool --> stamm
  mazed --> createTool
  createTool --> desk
  desk --> dash
  desk --> stamm
  desk --> quotes
```

The tenant opens a Mazed video call. The agent asks for the address, looks at the damage, and calls `find-contractor`. The app answers with the preferred contractor for that trade and Vienna district, whether they have an on-call service, and one sentence on how soon they respond. The agent says that sentence. It does not invent a firm. At the end of the call it calls `create-ticket` with the token from the lookup, so the ticket is assigned to that same firm and marked as informed.

## Current limitation: tickets are created from the call transcript

Mazed's API block currently cannot pass the fields the agent collects during the call (address, category, urgency and so on) to our API. So the live flow creates tickets from the **call transcript** instead:

- **Dashboard page "Gespräch übernehmen":** paste the transcript of a Mazed call. A language model extracts every ticket field with our exact German values. The page shows the result for review, and fields the model was unsure about are marked "bitte prüfen". One click creates the ticket and runs the normal assignment.
- **`POST /api/tickets/from-transcript`:** the same flow as an endpoint, in case Mazed can send the transcript automatically. Body: `{"transkript": "..."}`, plain text is accepted too. Header `X-API-Key`. There is no human review here, so uncertain fields are stored on the ticket and shown on the dashboard as "Bitte prüfen" until someone confirms them.

What this costs, honestly:

- The model can be wrong. That is why the dashboard flow has a review step and the endpoint flags what it is unsure about. A phone number whose last digits do not appear in the transcript is flagged as well. Unknown values fall back to safe defaults (category "Sonstiges", urgency "normal") and are flagged, never silently guessed.
- The transcript contains personal data and is sent to the language model provider you configure. The app does not store or log it. Use a provider you are allowed to send tenant data to.
- The mid-call `find-contractor` lookup and its `match_token` cannot be used in this flow. The contractor is assigned after the call by the same rules.
- It needs `LLM_API_KEY` and `LLM_MODEL` (and `LLM_BASE_URL` for a provider other than xAI) on the server. Without them the page and the endpoint say so. The extraction was tested against a local stand-in for the provider, not against a real one.
- Because the call costs money, the endpoint refuses to run on a public address without `TICKET_API_KEY`, the dashboard page without `DASHBOARD_PASSWORD`, and the app allows at most 30 extractions per 10 minutes.
- Without any language model key the page also accepts ready-made ticket data as JSON in the same box (same field names as `POST /api/tickets`). Then nothing is extracted automatically: someone has to prepare that JSON by hand or with a chat assistant, and the review step stays. This is a manual fallback, not automation.
- This is implemented in the Python app (`app.py`, `transkript.py`).

Small repairs and emergencies go only to that contractor. Larger planned work also prepares quote requests for two more firms. Nothing is emailed. The office clicks "Freigeben" to mark a draft as sent.

The tenant status page stays open through a secret link. The office dashboard asks for a password. The two tools ask for an API key.

## What each tool is for

| Tool | Used for |
|---|---|
| Mazed | The video agent. Prompt and tool schemas are in `mazed/`. |
| Apify | `scripts/import-firms.py` runs the Google Maps Scraper for "Installateur Wien", "Elektriker Wien" and "Glaser Wien", then imports the firms. |
| Olostep | `scripts/build-knowledge.py` fetches boiler fault-code pages (Vaillant, Viessmann, Junkers/Bosch) into `mazed/knowledge/` for the agent. |
| Grok Build | The public app: fixed address, Postgres so tickets survive a restart, and this deployment. |

Apify and Olostep are wired and tested against a local stand-in. A live call to those services needs the keys in `.env`. They were not run here, because this environment has no keys.

## Install and run on your computer

Python 3.9 or newer. No packages to install for the local app.

```bash
git clone https://github.com/nicoazem6-cpu/hausverwaltung-ticketdesk
cd hausverwaltung-ticketdesk
cp .env.example .env
python3 app.py
```

Open http://localhost:8000 . The first start creates `hausverwaltung.db` with example firms (plumbing, electrical, carpenter, glazier, several districts, some with on-call service) and three example tickets. Set `SEED_DEMO=0` to skip the example tickets. Delete the database file to start over.

Leave `TICKET_API_KEY` and `DASHBOARD_PASSWORD` empty for a local try. Fill them in before anything on the internet can call the app.

## Demo script

With the app running:

```bash
python3 scripts/demo.py
python3 scripts/demo.py --url https://YOUR-LIVE-ADDRESS
```

It plays three calls. Each one calls `find-contractor` and then `create-ticket`:

1. A Vaillant boiler, error code F.22, fixed with the tenant by refilling water.
2. A dripping siphon, small repair, the tenant speaks Turkish.
3. A damp patch, larger job, the preferred contractor plus two quote drafts.

Photos are the SVG files in `demo/`.

## Tests

```bash
python3 -m unittest discover -s tests
python3 scripts/check-secrets.py
```

The tests cover assignment, `find-contractor` (match, no match, on-call preference, the response-time sentence, and the link into `create-ticket` so the firm is assigned and marked informed), and tickets rejected when a required field is missing. Apify and Olostep are tested against a fake server.

## Live app

The internet copy is the Grok Build app. The address does not change when the server restarts, and the database keeps the tickets. The exact address is on the Publish card in this chat. After it is public it is also linked from the pull request.

Mazed calls it from outside, so the app has to be open to anyone with the address. The office pages still ask for the dashboard password, and the two tools still require the API key. Both values are on the Secrets card in this chat. Copy the API key into Mazed as the header `X-API-Key`. Copy the dashboard password when the browser asks for a login. Any user name is fine.

## Pitch video

Placeholder for the submission. A recording of a real Mazed call, at most two minutes, goes here:

- Video: _(add the link or file)_
- Still from that call: _(optional)_ `docs/real-call.png`

![Dashboard](docs/dashboard.png)

## API

`POST /api/find-contractor` with JSON `kategorie`, `adresse`, `dringlichkeit`, `art`. Header `X-API-Key`.

When a contractor exists the JSON contains `name`, `telefon`, `notdienst`, `reaktionszeit` (a full sentence), `match_token` and `contractor_id`. The same answer also has `gefunden`, `firma` and `rueckmeldung` (the short phrase: "innerhalb von 2 Stunden", "heute", or "innerhalb von 2 Werktagen"). Emergencies prefer a firm with on-call service. An emergency (`dringlichkeit` Notfall) goes only to that firm, even if `art` says a larger job. A Vienna postcode such as 1100 is the 10th district, and so is an address that starts with "10.,".

When nobody matches, `found` and `gefunden` are false and `satz` is the sentence to say. The app does not invent a firm.

`POST /api/tickets` takes the fields in `mazed/tool-create-ticket.json`. Pass `match_token` (or `contractor_id`) from the lookup so that firm is assigned and shown as "informiert". The same inputs without the token still pick the same firm. Required by the API: `adresse` and `art`.

`render.yaml` is a free Render setup (Frankfurt) for anyone who wants that host. It has no disk, so the database there is empty after a restart. The hackathon copy is the Grok Build app above, which keeps its data.

## Known limits

- "Freigeben" only marks a draft. No email is sent.
- District matching knows Vienna postcodes 1010 to 1230, district numbers, and an address written as "10., ...".
- Firms imported from Apify are not preferred contractors and have no on-call flag until someone sets that in the firm list.
- The tenant status page is German only.
