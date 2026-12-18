import { randomBytes } from "node:crypto";
import { sql, withTx } from "./db.js";
import { apiKeyOk, dashboardOk, published, sameOrigin } from "./auth.js";
import {
  ARTEN, STATI, GEWERKE, KEIN_GEWERK, KEIN_STAMM, REAKTION,
  artEffektiv, artVon, dringlichkeitVon, esc, firmaDeckt, gewerkErmitteln, gewerkVon, istNotfall, jetzt,
  mailBauen, reaktionszeitSatz, schluessel, ticketBezirk, validiereTicket, waehleStamm, zeitAnzeige,
} from "./logic.js";

const SPALTEN = {
  name: ["title", "name", "firmenname", "firma"],
  gewerk: ["categoryname", "category", "categories/0", "categories.0", "kategorie", "gewerk"],
  telefon: ["phone", "phoneunformatted", "telefon", "phones/0", "phones.0"],
  plz: ["postalcode", "postal code", "plz", "zip", "bezirke"],
  adresse: ["address", "adresse", "street"],
};
const EMAIL_RX = /[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}/;

function token(n = 12) {
  return randomBytes(n).toString("base64url");
}

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

function html(body, status = 200) {
  return new Response(body, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

function redirect(url, msg = "") {
  if (msg) url += (url.includes("?") ? "&" : "?") + "msg=" + encodeURIComponent(msg);
  return new Response(null, { status: 303, headers: { Location: url, "Cache-Control": "no-store" } });
}

function text(body, status = 200, extra = {}) {
  return new Response(body, {
    status,
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...extra },
  });
}

function badge(label, cls = "") {
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

function dringBadge(d) {
  return badge(d, { Notfall: "b-notfall", dringend: "b-dringend" }[d] || "b-normal");
}

function statusBadge(s) {
  return badge(s, { neu: "b-neu", erledigt: "b-ok" }[s] || "b-info");
}

function pruefBadge(s) {
  return badge(s, { "in Ordnung": "b-ok", "auffällig": "b-dringend" }[s] || "b-normal");
}

function layout(titel, inhalt, aktiv, msg) {
  const flash = msg ? `<div class="hinweis">${esc(msg)}</div>` : "";
  const nav = (href, textLabel, key) => `<a href="${href}"${aktiv === key ? " class=aktiv" : ""}>${textLabel}</a>`;
  return `<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(titel)} | Hausverwaltung</title>
<link rel="stylesheet" href="/static/style.css"></head><body>
<header class="kopf"><div class="breit">
<a class="marke" href="/">Hausverwaltung</a>
<nav>${nav("/", "Tickets", "tickets")}${nav("/firmen", "Firmen", "firmen")}${nav("/firmen/import", "CSV-Import", "import")}</nav>
</div></header><main class="breit">${flash}${inhalt}</main></body></html>`;
}

function nichtGefunden(msg) {
  return html(layout("Nicht gefunden", "<h1>Nicht gefunden</h1><p><a href=\"/\">Zur Ticketliste</a></p>", "", msg), 404);
}

function baseOf(req) {
  const configured = (process.env.BASE_URL || "").trim().replace(/\/$/, "");
  if (configured) return configured;
  return "";
}

function statusLink(req, tok) {
  const base = baseOf(req);
  return `${base}/status/${tok}`;
}

async function one(q, statement, params = []) {
  const rows = await q(statement, params);
  return rows[0] || null;
}

async function firmaAusVerknuepfung(q, matchToken, contractorId) {
  const tokenValue = String(matchToken || "").trim().slice(0, 80);
  if (tokenValue) {
    const row = await one(q, "SELECT firma_id FROM contractor_matches WHERE token=$1", [tokenValue]);
    if (row) {
      await q("UPDATE contractor_matches SET verwendet=1 WHERE token=$1", [tokenValue]);
      return row.firma_id;
    }
  }
  if (contractorId == null || contractorId === "") return null;
  const cid = Number(contractorId);
  if (!Number.isInteger(cid) || cid <= 0) return null;
  const row = await one(q, "SELECT 1 AS ok FROM firmen WHERE id=$1", [cid]);
  return row ? cid : null;
}

async function zuordnen(q, ticketId, base, matchToken = "", contractorId = null) {
  const t = await one(q, "SELECT * FROM tickets WHERE id=$1", [ticketId]);
  if (t.status === "erledigt") return "Ticket ist erledigt, keine Zuordnung.";
  const freigegeben = Number((await one(q, "SELECT COUNT(*) AS n FROM anfragen WHERE ticket_id=$1 AND freigegeben=1", [ticketId])).n);
  if (freigegeben) return "Es gibt bereits freigegebene Anfragen, keine automatische Neuzuordnung.";
  await q("DELETE FROM anfragen WHERE ticket_id=$1 AND freigegeben=0", [ticketId]);
  await q("UPDATE tickets SET firma_id=NULL, informiert=0 WHERE id=$1", [ticketId]);
  if (t.status !== "neu") await q("UPDATE tickets SET status='neu' WHERE id=$1", [ticketId]);

  const festeId = await firmaAusVerknuepfung(q, matchToken, contractorId);
  if (Number(t.bereits_geloest) && !festeId) {
    const hinweis = "Als bereits gelöst gemeldet. Keine automatische Zuordnung. Bitte prüfen und ggf. auf erledigt setzen.";
    await q("UPDATE tickets SET hinweis=$1 WHERE id=$2", [hinweis, ticketId]);
    return hinweis;
  }
  let gew = gewerkErmitteln(t.kategorie, t.gewerk);
  if (gew && gew !== t.gewerk) await q("UPDATE tickets SET gewerk=$1 WHERE id=$2", [gew, ticketId]);
  const einsatz = artEffektiv(t.art, t.dringlichkeit);
  const tokens = ticketBezirk(t.adresse, t.bezirk);
  const firmen = await q("SELECT * FROM firmen ORDER BY id");
  const hinweise = [];
  let gewaehlt = null;
  let informiert = 0;
  let passend = [];
  if (festeId) {
    const row = await one(q, "SELECT * FROM firmen WHERE id=$1", [festeId]);
    if (row) {
      gewaehlt = row;
      informiert = 1;
    } else hinweise.push("Die im Gespräch genannte Firma ist nicht mehr hinterlegt. Es wird neu zugeordnet.");
  }
  if (!gewaehlt) {
    if (!gew) {
      const hinweis = "Gewerk nicht erkannt. Bitte Firma manuell zuweisen.";
      await q("UPDATE tickets SET hinweis=$1 WHERE id=$2", [hinweis, ticketId]);
      return hinweis;
    }
    const [wahl, extra, liste] = waehleStamm(firmen, gew, tokens, einsatz === "notfall");
    gewaehlt = wahl;
    passend = liste;
    hinweise.push(...extra);
  } else if (gew) passend = firmen.filter((f) => gewerkVon(f.gewerk) === gew);

  if (gewaehlt) {
    await q("UPDATE tickets SET firma_id=$1, informiert=$2 WHERE id=$3", [gewaehlt.id, informiert, ticketId]);
    if ((einsatz === "notfall" || einsatz === "kleinreparatur") && !Number(t.bereits_geloest)) {
      await q("UPDATE tickets SET status='Firma beauftragt' WHERE id=$1", [ticketId]);
    }
  }
  if (Number(t.bereits_geloest) && informiert) {
    hinweise.unshift("Als bereits gelöst gemeldet. Die im Gespräch genannte Firma ist vermerkt.");
  }
  if (einsatz === "groessere_arbeit" && !Number(t.bereits_geloest)) {
    const aktuell = await one(q, "SELECT * FROM tickets WHERE id=$1", [ticketId]);
    let kand = passend.filter((f) => !gewaehlt || f.id !== gewaehlt.id);
    kand.sort((a, b) => Number(!firmaDeckt(a, tokens)) - Number(!firmaDeckt(b, tokens)) || a.id - b.id);
    kand.sort((a, b) => Number(!a.email) - Number(!b.email));
    for (const f of kand.slice(0, 2)) {
      const [betreff, text] = mailBauen(aktuell, f, base);
      await q("INSERT INTO anfragen (ticket_id, firma_id, betreff, text) VALUES ($1,$2,$3,$4)", [ticketId, f.id, betreff, text]);
    }
    if (kand.length < 2) hinweise.push(`Nur ${kand.length} weitere Firma(en) für ${gew} vorhanden, zwei sind vorgesehen.`);
  }
  const hinweis = hinweise.join(" ");
  await q("UPDATE tickets SET hinweis=$1 WHERE id=$2", [hinweis, ticketId]);
  return hinweis;
}

async function createTicket(q, c, base, erstellt = null) {
  const gew = gewerkErmitteln(c.kategorie, c.gewerk);
  const rows = await q(
    `INSERT INTO tickets (token, erstellt, adresse, top, name, telefon, sprache, kategorie,
      gewerk, bezirk, art, dringlichkeit, befund, geraet, fehlercode, pruefpunkte, fotos,
      bereits_geloest, zusammenfassung)
     VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19) RETURNING id`,
    [token(), erstellt || jetzt(), c.adresse, c.top || "", c.name || "", c.telefon || "", c.sprache || "",
      c.kategorie || "", gew, c.bezirk || "", c.art, c.dringlichkeit || "normal", c.befund || "", c.geraet || "",
      c.fehlercode || "", JSON.stringify(c.pruefpunkte || []), JSON.stringify(c.fotos || []),
      c.bereits_geloest ? 1 : 0, c.zusammenfassung || ""],
  );
  const id = rows[0].id;
  await zuordnen(q, id, base, c.match_token || "", c.contractor_id);
  return id;
}

const BEISPIEL_FIRMEN = [
  ["Haustechnik Berger GmbH", "Sanitär", "+43 1 715 11 20", "office@berger-haustechnik.example", "1020, 1030, 1040", 1, 1],
  ["Elektro Novak e.U.", "Elektro", "+43 1 715 22 30", "service@novak-elektro.example", "1020, 1030, 1100", 1, 1],
  ["Installationen Gruber KG", "Sanitär", "+43 1 715 33 40", "angebote@gruber-installationen.example", "1020, 1030, 1110", 0, 0],
  ["Wärme und Wasser Hofer", "Heizung", "+43 1 715 44 50", "anfrage@hofer-waerme.example", "alle", 1, 0],
  ["Elektrotechnik Maier GmbH", "Elektro", "+43 1 715 55 60", "kontakt@maier-elektrotechnik.example", "1030, 1100, 1110", 0, 0],
  ["Tischlerei Leitner GmbH", "Tischler", "+43 1 715 66 70", "office@tischlerei-leitner.example", "1010, 1040, 1060, 1070, 1100", 1, 1],
  ["Glaserei Sommer", "Glaser", "+43 1 715 77 80", "werkstatt@glaserei-sommer.example", "1050, 1060, 1070, 1100", 1, 1],
  ["Rohrfix Zehn GmbH", "Sanitär", "+43 1 715 99 01", "buero@rohrfix-zehn.example", "1100", 0, 1],
  ["Sanitär Kovacs GmbH", "Sanitär", "+43 1 715 88 90", "notdienst@sanitaer-kovacs.example", "1100, 1110, 1120", 1, 1],
];

function vorMinuten(min) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/Vienna", hour12: false,
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit",
  }).formatToParts(new Date(Date.now() - min * 60000));
  const g = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  const hour = g.hour === "24" ? "00" : g.hour;
  return `${g.year}-${g.month}-${g.day} ${hour}:${g.minute}:${g.second}`;
}

async function ensureReady() {
  const g = globalThis;
  g.ticketdeskReady ??= seed().catch((error) => {
    g.ticketdeskReady = undefined;
    throw error;
  });
  await g.ticketdeskReady;
}

async function seed() {
  await sql("SELECT 1");
  const firms = Number((await sql("SELECT COUNT(*) AS n FROM firmen"))[0].n);
  if (!firms) {
    for (const row of BEISPIEL_FIRMEN) {
      await sql("INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm) VALUES ($1,$2,$3,$4,$5,$6,$7)", row);
    }
  }
  if ((process.env.SEED_DEMO || "1") === "0") return;
  const tickets = Number((await sql("SELECT COUNT(*) AS n FROM tickets"))[0].n);
  if (tickets) return;
  const beispiele = [
    [{ adresse: "Musterstraße 12, 1020 Wien", top: "7", name: "Marta Kowalska", telefon: "+43 660 5550101", sprache: "Polnisch", kategorie: "Wasserschaden", art: "notfall", dringlichkeit: "Notfall", befund: "Rohr unter der Küchenspüle gebrochen, Wasser läuft in den Unterschrank. Absperrhahn wurde nicht gefunden.", bereits_geloest: false, zusammenfassung: "Rohrbruch unter der Küchenspüle, aktiver Wasseraustritt.", pruefpunkte: [{ punkt: "Absperrhahn gefunden", status: "nicht erkennbar" }, { punkt: "Wasser läuft weiterhin", status: "auffällig" }, { punkt: "Steckdosen in der Nähe nass", status: "in Ordnung" }], fotos: ["/static/beispiel-1.svg"] }, 35],
    [{ adresse: "Beispielgasse 3, 1030 Wien", top: "12", name: "Jonas Huber", telefon: "+43 660 5550102", sprache: "Deutsch", kategorie: "Elektrik", art: "kleinreparatur", dringlichkeit: "normal", befund: "Steckdose im Wohnzimmer führt keinen Strom. Sicherung ist eingeschaltet.", geraet: "Steckdose Wohnzimmer", bereits_geloest: false, zusammenfassung: "Einzelne Steckdose ohne Strom, Sicherungen unauffällig.", pruefpunkte: [{ punkt: "Sicherung eingeschaltet", status: "in Ordnung" }, { punkt: "FI-Schalter ausgelöst", status: "in Ordnung" }, { punkt: "Steckdose verfärbt oder verschmort", status: "nicht erkennbar" }], fotos: ["/static/beispiel-2.svg"] }, 190],
    [{ adresse: "Beispielgasse 3, 1030 Wien", top: "4", name: "Ayse Demir", telefon: "+43 660 5550103", sprache: "Türkisch", kategorie: "Heizung und Therme", art: "groessere_arbeit", dringlichkeit: "normal", befund: "Gastherme meldet seit Wochen wiederholt Fehler, Warmwasser fällt aus. Gerät ist laut Mieterin etwa 18 Jahre alt, Austausch wahrscheinlich.", geraet: "Gastherme, Typ unbekannt", fehlercode: "F28", bereits_geloest: false, zusammenfassung: "Alte Gastherme mit Fehlercode F28, Austausch oder größere Reparatur prüfen.", pruefpunkte: [{ punkt: "Wasserdruck der Heizung", status: "in Ordnung" }, { punkt: "Gasgeruch", status: "in Ordnung" }, { punkt: "Typenschild lesbar", status: "nicht erkennbar" }], fotos: ["/static/beispiel-3.svg"] }, 1500],
  ];
  await withTx(async (q) => {
    const again = Number((await one(q, "SELECT COUNT(*) AS n FROM tickets")).n);
    if (again) return;
    for (const [c, min] of beispiele) await createTicket(q, c, "", vorMinuten(min));
  });
}

async function findContractor(q, d) {
  const fehler = [];
  if (!d || typeof d !== "object" || Array.isArray(d)) return [null, ["Der Body muss ein JSON-Objekt sein."]];
  const adresse = String(d.adresse || "").trim().slice(0, 300);
  const kategorie = String(d.kategorie || "").trim().slice(0, 200);
  if (!adresse) fehler.push("adresse fehlt.");
  if (!kategorie) fehler.push("kategorie fehlt.");
  let dring = null;
  if (d.dringlichkeit == null || d.dringlichkeit === "") fehler.push("dringlichkeit fehlt.");
  else {
    dring = dringlichkeitVon(d.dringlichkeit);
    if (!dring) fehler.push("dringlichkeit ungültig (erlaubt: Notfall, dringend, normal).");
  }
  const art = artVon(d.art);
  if (!art) fehler.push("art fehlt oder ist ungültig (erlaubt: kleinreparatur, notfall, groessere_arbeit).");
  if (fehler.length) return [null, fehler];
  const gew = gewerkErmitteln(kategorie, String(d.gewerk || "").trim().slice(0, 100));
  const tokens = ticketBezirk(adresse, String(d.bezirk || "").trim().slice(0, 100));
  const bezirkText = [...tokens].sort((a, b) => Number(a) - Number(b)).join(", ");
  if (!gew) {
    return [{ found: false, gefunden: false, firma: null, gewerk: null, bezirk: bezirkText,
      rueckmeldung: null, satz: KEIN_GEWERK, hinweis: KEIN_GEWERK }, []];
  }
  const firmen = await q("SELECT * FROM firmen ORDER BY id");
  const einsatz = artEffektiv(art, dring);
  const [gewaehlt, hinweise] = waehleStamm(firmen, gew, tokens, einsatz === "notfall");
  if (!gewaehlt) {
    const grund = hinweise.length ? hinweise.join(" ") : KEIN_STAMM;
    return [{ found: false, gefunden: false, firma: null, gewerk: gew, bezirk: bezirkText,
      rueckmeldung: null, satz: KEIN_STAMM, hinweis: grund }, []];
  }
  const match = token(18);
  await q("INSERT INTO contractor_matches (token, firma_id, erstellt) VALUES ($1,$2,$3)", [match, gewaehlt.id, jetzt()]);
  const satz = reaktionszeitSatz(dring, gewaehlt.name);
  let hinweis = hinweise.join(" ");
  if (einsatz === "groessere_arbeit") {
    hinweis = (hinweis ? hinweis + " " : "") + "Größere Arbeit: Zusätzlich werden zwei weitere Firmen um ein Angebot gebeten. Versendet wird erst nach Freigabe durch die Hausverwaltung.";
  }
  const notdienst = Boolean(Number(gewaehlt.notdienst));
  return [{
    found: true, gefunden: true, contractor_id: gewaehlt.id, match_token: match,
    name: gewaehlt.name, telefon: gewaehlt.telefon, notdienst, gewerk: gew, bezirk: bezirkText,
    firma: { name: gewaehlt.name, telefon: gewaehlt.telefon, notdienst },
    reaktionszeit: satz, satz, rueckmeldung: REAKTION[dring], hinweis,
  }, []];
}

function parseCsv(bytes) {
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    text = new TextDecoder("latin1").decode(bytes);
  }
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  const first = text.split(/\r?\n/, 1)[0] || "";
  let delim = ",";
  let best = -1;
  for (const c of [",", ";", "\t"]) {
    const n = first.split(c).length;
    if (n > best) { best = n; delim = c; }
  }
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false;
      } else field += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === delim) { row.push(field); field = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(field); rows.push(row); row = []; field = "";
    } else field += ch;
  }
  if (field || row.length) { row.push(field); rows.push(row); }
  if (!rows.length) return [];
  const header = rows[0].map((h) => h.trim());
  return rows.slice(1).filter((r) => r.some((c) => String(c).trim())).map((r) => {
    const o = {};
    header.forEach((h, i) => { if (h) o[h] = r[i] ?? ""; });
    return o;
  });
}

async function csvImport(q, zeilen) {
  const stat = { neu: 0, doppelt: 0, ohne_name: 0, geschlossen: 0, ohne_email: 0 };
  const vorhanden = new Set((await q("SELECT name, telefon FROM firmen")).map((f) => `${schluessel(f.name)}|${String(f.telefon).replace(/\D/g, "")}`));
  for (const roh of zeilen.slice(0, 5000)) {
    const z = {};
    for (const [k, v] of Object.entries(roh)) if (k) z[k.trim().toLowerCase()] = String(v || "").trim();
    const erste = (key) => SPALTEN[key].map((c) => z[c]).find(Boolean) || "";
    if (["true"].includes(String(z.permanentlyclosed || "").toLowerCase()) || ["true"].includes(String(z.temporarilyclosed || "").toLowerCase())) {
      stat.geschlossen += 1;
      continue;
    }
    const name = erste("name");
    if (!name) { stat.ohne_name += 1; continue; }
    const telefon = erste("telefon");
    let email = "";
    for (const [k, v] of Object.entries(z)) {
      if (k.startsWith("email") && v) {
        const m = v.match(EMAIL_RX);
        if (m) { email = m[0]; break; }
      }
    }
    let plz = erste("plz");
    if (!plz) {
      const m = erste("adresse").match(/\b(\d{4})\b/);
      plz = m ? m[1] : "";
    }
    const kat = erste("gewerk");
    const gewerk = gewerkVon(kat) || kat;
    const key = `${schluessel(name)}|${telefon.replace(/\D/g, "")}`;
    if (vorhanden.has(key)) { stat.doppelt += 1; continue; }
    vorhanden.add(key);
    if (!email) stat.ohne_email += 1;
    await q("INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm) VALUES ($1,$2,$3,$4,$5,0,0)",
      [name.slice(0, 200), gewerk.slice(0, 100), telefon.slice(0, 60), email.slice(0, 200), plz.slice(0, 300)]);
    stat.neu += 1;
  }
  return stat;
}

function zeile(label, wert) {
  return `<tr><th>${esc(label)}</th><td>${wert}</td></tr>`;
}

async function seiteDashboard(req) {
  const url = new URL(req.url);
  let sel = url.searchParams.get("status") || "";
  if (!STATI.includes(sel)) sel = "";
  const rows = sel
    ? await sql(`SELECT t.*, f.name AS firma_name,
        (SELECT COUNT(*) FROM anfragen a WHERE a.ticket_id=t.id AND a.freigegeben=0) AS offen
        FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id WHERE t.status=$1
        ORDER BY (CASE WHEN t.status!='erledigt' AND (t.art='notfall' OR t.dringlichkeit='Notfall') THEN 0 ELSE 1 END),
                 (t.status='erledigt'), t.erstellt DESC, t.id DESC`, [sel])
    : await sql(`SELECT t.*, f.name AS firma_name,
        (SELECT COUNT(*) FROM anfragen a WHERE a.ticket_id=t.id AND a.freigegeben=0) AS offen
        FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id
        ORDER BY (CASE WHEN t.status!='erledigt' AND (t.art='notfall' OR t.dringlichkeit='Notfall') THEN 0 ELSE 1 END),
                 (t.status='erledigt'), t.erstellt DESC, t.id DESC`);
  const zaehlerRows = await sql("SELECT status, COUNT(*) AS n FROM tickets GROUP BY status");
  const zaehler = Object.fromEntries(zaehlerRows.map((r) => [r.status, Number(r.n)]));
  const gesamt = Object.values(zaehler).reduce((a, b) => a + b, 0);
  const ohne = Number((await sql(`SELECT COUNT(*) AS n FROM tickets WHERE status!='erledigt' AND firma_id IS NULL
    AND (art='notfall' OR dringlichkeit='Notfall')`))[0].n);
  const filter = [`<a class="filter${sel ? "" : " aktiv"}" href="/">Alle (${gesamt})</a>`];
  for (const s of STATI) {
    filter.push(`<a class="filter${sel === s ? " aktiv" : ""}" href="/?status=${encodeURIComponent(s)}">${esc(s)} (${zaehler[s] || 0})</a>`);
  }
  const warn = ohne ? `<div class="warnung"><strong>${ohne} offene(r) Notfall ohne zugewiesene Firma.</strong> Bitte sofort manuell zuweisen.</div>` : "";
  const zeilen = rows.map((r) => {
    const hin = [];
    if (r.status !== "erledigt") {
      if (Number(r.bereits_geloest)) hin.push("Als bereits gelöst gemeldet, bitte prüfen");
      if (r.firma_id == null) hin.push("Keine Firma zugewiesen");
      if (Number(r.offen)) hin.push(`${r.offen} Anfrage(n) warten auf Freigabe`);
    }
    const cls = r.status !== "erledigt" && istNotfall(r) ? "notfall" : "";
    return `<tr class="${cls}"><td><a href="/ticket/${r.id}">#${r.id}</a></td>
<td>${esc(zeitAnzeige(r.erstellt))}</td><td>${dringBadge(r.dringlichkeit)}</td>
<td>${esc(r.adresse)}${r.top ? ", Top " + esc(r.top) : ""}</td>
<td>${esc(r.kategorie)}<br><span class="klein">${esc(ARTEN[r.art] || r.art)}</span></td>
<td>${r.firma_name ? esc(r.firma_name) : '<span class="klein">keine</span>'}</td>
<td>${statusBadge(r.status)}</td><td class="klein">${esc(hin.join("; "))}</td></tr>`;
  });
  if (!zeilen.length) zeilen.push('<tr><td colspan="8" class="leer">Keine Tickets in dieser Ansicht.</td></tr>');
  const body = `<h1>Tickets</h1>${warn}<div class="filterleiste">${filter.join("")}</div>
<table class="liste"><thead><tr><th>Nr.</th><th>Erstellt</th><th>Dringlichkeit</th><th>Adresse</th>
<th>Kategorie und Art</th><th>Firma</th><th>Status</th><th>Hinweis</th></tr></thead>
<tbody>${zeilen.join("")}</tbody></table>`;
  return html(layout("Tickets", body, "tickets", url.searchParams.get("msg") || ""));
}

async function seiteTicket(req, id) {
  const url = new URL(req.url);
  const t = await one(sql, `SELECT t.*, f.name AS firma_name, f.telefon AS firma_tel, f.email AS firma_mail
    FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id WHERE t.id=$1`, [id]);
  if (!t) return nichtGefunden();
  const punkte = JSON.parse(t.pruefpunkte || "[]");
  const fotos = JSON.parse(t.fotos || "[]");
  const firmen = await sql("SELECT * FROM firmen ORDER BY name");
  const anfragen = await sql(`SELECT a.*, f.name AS fname, f.email AS femail FROM anfragen a
    JOIN firmen f ON f.id=a.firma_id WHERE ticket_id=$1 ORDER BY a.id`, [id]);
  const link = statusLink(req, t.token);
  const stamm = [
    zeile("Erstellt", esc(zeitAnzeige(t.erstellt))),
    zeile("Adresse", esc(t.adresse)),
    zeile("Top", esc(t.top) || "&nbsp;"),
    zeile("Mieter", esc(t.name)),
    zeile("Telefon", esc(t.telefon)),
    zeile("Sprache", esc(t.sprache)),
    zeile("Kategorie", esc(t.kategorie)),
    zeile("Gewerk (erkannt)", esc(t.gewerk) || "nicht erkannt"),
    zeile("Bezirk (Angabe)", esc(t.bezirk) || "aus Adresse abgeleitet"),
    zeile("Gerät", esc(t.geraet)),
    zeile("Fehlercode", esc(t.fehlercode)),
    zeile("Bereits gelöst", Number(t.bereits_geloest) ? "ja" : "nein"),
  ].join("");
  const pp = punkte.map((p) => `<tr><td>${esc(p.punkt)}</td><td>${pruefBadge(p.status)}</td><td>${p.foto ? `<a href="${esc(p.foto)}" target="_blank" rel="noopener noreferrer">Foto</a>` : ""}</td></tr>`).join("")
    || '<tr><td colspan="3" class="leer">Keine Prüfpunkte erfasst.</td></tr>';
  const fo = fotos.map((u, i) => `<a class="foto" href="${esc(u)}" target="_blank" rel="noopener noreferrer"><img src="${esc(u)}" alt="Foto ${i + 1} zum Ticket" loading="lazy"></a>`).join("")
    || '<p class="klein">Keine Fotos.</p>';
  const firmaBlock = t.firma_id
    ? `<p><strong>${esc(t.firma_name)}</strong> ${Number(t.informiert) ? badge("informiert", "b-ok") : ""}<br>Telefon ${esc(t.firma_tel) || "nicht hinterlegt"}<br>E-Mail ${esc(t.firma_mail) || "nicht hinterlegt"}</p>`
    : '<p class="klein">Noch keine Firma zugewiesen.</p>';
  const opts = '<option value="">keine Firma</option>' + firmen.map((f) => `<option value="${f.id}"${f.id === t.firma_id ? " selected" : ""}>${esc(f.name)} (${esc(f.gewerk)}${Number(f.stamm) ? ", Stamm" : ""})</option>`).join("");
  let anfr = "";
  if (t.art === "groessere_arbeit") {
    const teile = anfragen.map((a) => {
      const kopf = Number(a.freigegeben)
        ? `<p>${badge("Als versendet markiert", "b-ok")} am ${esc(zeitAnzeige(a.freigegeben_am))}. <span class="klein">Es wurde keine E-Mail tatsächlich verschickt.</span></p>`
        : `<p>${badge("Entwurf, wartet auf Freigabe", "b-dringend")}</p>`;
      let aktion = "";
      if (!Number(a.freigegeben)) {
        const fopts = firmen.map((f) => `<option value="${f.id}"${f.id === a.firma_id ? " selected" : ""}>${esc(f.name)} (${esc(f.gewerk)})</option>`).join("");
        const frei = a.femail
          ? `<form method="post" action="/anfrage/${a.id}/freigeben" class="inline"><button class="primaer">Freigeben</button></form>`
          : '<span class="klein">Freigabe nicht möglich: keine E-Mail-Adresse bei dieser Firma.</span>';
        aktion = `<div class="aktionen">${frei}<form method="post" action="/anfrage/${a.id}/empfaenger" class="inline"><select name="firma_id">${fopts}</select> <button>Empfänger ändern</button></form></div>`;
      }
      return `<div class="karte"><p><strong>An:</strong> ${esc(a.fname)} &lt;${esc(a.femail) || "keine E-Mail"}&gt;<br><strong>Betreff:</strong> ${esc(a.betreff)}</p>${kopf}<pre class="mail">${esc(a.text)}</pre>${aktion}</div>`;
    });
    anfr = "<h2>Anfrage-Mails</h2>" + (teile.join("") || '<p class="klein">Keine Entwürfe vorhanden. Es wurden keine passenden weiteren Firmen gefunden.</p>');
  }
  const statusOpts = STATI.map((s) => `<option${s === t.status ? " selected" : ""}>${esc(s)}</option>`).join("");
  const erledigt = t.status === "erledigt" ? "" : `<form method="post" action="/ticket/${id}/status" class="inline"><input type="hidden" name="status" value="erledigt"><button class="primaer">Als erledigt markieren</button></form>`;
  const hinweis = t.hinweis ? `<div class="warnung">${esc(t.hinweis)}</div>` : "";
  const body = `<p class="zurueck"><a href="/">Zurück zur Ticketliste</a></p>
<h1>Ticket #${t.id} ${dringBadge(t.dringlichkeit)} ${statusBadge(t.status)}</h1>
<p class="klein">Art: ${esc(ARTEN[t.art] || t.art)}</p>${hinweis}
<div class="zwei"><section><h2>Meldung</h2>
<p class="zusammenfassung">${esc(t.zusammenfassung) || "Keine Zusammenfassung."}</p>
<h3>Befund</h3><p>${esc(t.befund) || "Kein Befund erfasst."}</p>
<table class="daten">${stamm}</table></section>
<section><h2>Firma</h2>${firmaBlock}
<form method="post" action="/ticket/${id}/firma" class="reihe"><select name="firma_id">${opts}</select><button>Firma setzen</button></form>
<form method="post" action="/ticket/${id}/zuordnen" class="reihe"><button>Automatisch neu zuordnen</button>
<span class="klein">Verwirft nicht freigegebene Entwürfe und rechnet neu.</span></form>
<h2>Status</h2><div class="aktionen">${erledigt}
<form method="post" action="/ticket/${id}/status" class="inline"><select name="status">${statusOpts}</select><button>Status setzen</button></form></div>
<h2>Link für den Mieter</h2><p><a href="/status/${esc(t.token)}">${esc(link || "/status/" + t.token)}</a></p>
<p class="klein">Diese Seite zeigt nur Status und Zusammenfassung, keine Firmenkontakte.</p></section></div>
<h2>Prüfpunkte</h2><table class="liste schmal"><thead><tr><th>Punkt</th><th>Status</th><th>Foto</th></tr></thead><tbody>${pp}</tbody></table>
<h2>Fotos</h2><div class="fotos">${fo}</div>${anfr}`;
  return html(layout(`Ticket #${id}`, body, "tickets", url.searchParams.get("msg") || ""));
}

async function seiteFirmen(req) {
  const url = new URL(req.url);
  const q = (url.searchParams.get("q") || "").trim();
  const rows = q
    ? await sql("SELECT * FROM firmen WHERE name ILIKE $1 OR gewerk ILIKE $2 OR bezirke ILIKE $3 ORDER BY stamm DESC, gewerk, name", [`%${q}%`, `%${q}%`, `%${q}%`])
    : await sql("SELECT * FROM firmen ORDER BY stamm DESC, gewerk, name");
  const zeilen = rows.map((r) => `<tr><td><a href="/firmen/${r.id}">${esc(r.name)}</a></td><td>${esc(r.gewerk)}</td>
<td>${esc(r.telefon)}</td><td>${esc(r.email)}</td><td>${esc(r.bezirke)}</td>
<td>${Number(r.notdienst) ? "ja" : "nein"}</td><td>${Number(r.stamm) ? badge("Stamm", "b-ok") : "nein"}</td>
<td><form method="post" action="/firmen/${r.id}/stamm" class="inline"><button>${Number(r.stamm) ? "Stamm entfernen" : "Als Stamm markieren"}</button></form></td></tr>`);
  if (!zeilen.length) zeilen.push('<tr><td colspan="8" class="leer">Keine Firmen gefunden.</td></tr>');
  const body = `<h1>Firmen</h1><div class="aktionen"><a class="knopf primaer" href="/firmen/neu">Neue Firma</a>
<a class="knopf" href="/firmen/import">CSV importieren</a>
<form method="get" action="/firmen" class="inline"><input name="q" value="${esc(q)}" placeholder="Suche"> <button>Suchen</button></form></div>
<table class="liste"><thead><tr><th>Name</th><th>Gewerk</th><th>Telefon</th><th>E-Mail</th><th>Bezirke</th><th>Notdienst</th><th>Stamm</th><th></th></tr></thead>
<tbody>${zeilen.join("")}</tbody></table>`;
  return html(layout("Firmen", body, "firmen", url.searchParams.get("msg") || ""));
}

function firmaFormular(f, fehler, aktion, titel) {
  f = f || {};
  const v = (k) => esc(f[k] ?? "");
  const chk = (k) => (f[k] ? " checked" : "");
  const gew = Object.keys(GEWERKE).map((g) => `<option value="${esc(g)}">`).join("");
  return `<p class="zurueck"><a href="/firmen">Zurück zur Firmenliste</a></p><h1>${esc(titel)}</h1>
${fehler ? `<div class="warnung">${esc(fehler)}</div>` : ""}
<form method="post" action="${aktion}" class="formular">
<label>Name<input name="name" value="${v("name")}" required maxlength="200"></label>
<label>Gewerk<input name="gewerk" value="${v("gewerk")}" list="gewerke" maxlength="100">
<datalist id="gewerke">${gew}</datalist>
<span class="klein">Frei eintragbar. Erkannt werden unter anderem Sanitär, Heizung, Installateur, Elektro, Schlüsseldienst, Maler, Dach, Tischler.</span></label>
<label>Telefon<input name="telefon" value="${v("telefon")}" maxlength="60"></label>
<label>E-Mail<input name="email" type="email" value="${v("email")}" maxlength="200"></label>
<label>Bezirke<input name="bezirke" value="${v("bezirke")}" maxlength="300">
<span class="klein">Bezirksnummern oder PLZ, durch Komma getrennt, z. B. "1020, 1030, 1100" oder "2, 3, 10". "alle" steht für das ganze Stadtgebiet.</span></label>
<label class="check"><input type="checkbox" name="notdienst" value="1"${chk("notdienst")}> Notdienst (auch außerhalb der Geschäftszeiten erreichbar)</label>
<label class="check"><input type="checkbox" name="stamm" value="1"${chk("stamm")}> Stammhandwerker</label>
<div class="aktionen"><button class="primaer">Speichern</button> <a href="/firmen">Abbrechen</a></div></form>`;
}

function firmaPruefen(f) {
  if (!String(f.name || "").trim()) return "Name fehlt.";
  if (f.email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(f.email).trim())) return "E-Mail-Adresse sieht ungültig aus.";
  return "";
}

function firmaFelder(f) {
  return [String(f.name || "").trim().slice(0, 200), String(f.gewerk || "").trim().slice(0, 100),
    String(f.telefon || "").trim().slice(0, 60), String(f.email || "").trim().slice(0, 200),
    String(f.bezirke || "").trim().slice(0, 300), f.notdienst ? 1 : 0, f.stamm ? 1 : 0];
}

async function seiteMieter(req, tok) {
  const t = await one(sql, "SELECT t.*, f.name AS firma_name FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id WHERE t.token=$1", [tok]);
  if (!t) return nichtGefunden();
  const textMap = {
    neu: "Ihre Meldung ist bei uns eingegangen und wird bearbeitet.",
    "Firma beauftragt": "Wir haben eine Handwerksfirma mit Ihrem Anliegen beauftragt." + (t.firma_name ? ` Beauftragte Firma: ${t.firma_name}.` : ""),
    "Angebote angefragt": "Für die notwendigen Arbeiten holen wir derzeit Angebote ein.",
    erledigt: "Ihr Anliegen ist als erledigt markiert.",
  };
  const schritte = ["neu", "Firma beauftragt", "Angebote angefragt", "erledigt"];
  const labels = { neu: "Eingegangen", "Firma beauftragt": "Firma beauftragt", "Angebote angefragt": "Angebote angefragt", erledigt: "Erledigt" };
  const li = schritte.map((s) => `<li class="${s === t.status ? "aktuell" : ""}">${labels[s]}</li>`).join("");
  const notruf = istNotfall(t) && t.status !== "erledigt" ? '<p class="warnung">Bei akuter Gefahr für Personen wählen Sie bitte sofort den Notruf 112.</p>' : "";
  const body = `<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Status Ihrer Meldung</title><link rel="stylesheet" href="/static/style.css"></head>
<body class="mieter"><main class="schmal-seite"><h1>Status Ihrer Meldung</h1>
<p class="klein">Meldung Nr. ${t.id} vom ${esc(zeitAnzeige(t.erstellt))}<br>${esc(t.adresse)}${t.top ? ", Top " + esc(t.top) : ""}</p>
<p class="aktuell-status">${statusBadge(t.status)}</p><p>${esc(textMap[t.status] || "")}</p>${notruf}
<ol class="schritte">${li}</ol><h2>Ihre Meldung</h2>
<p><strong>Kategorie:</strong> ${esc(t.kategorie) || "nicht angegeben"}</p>
<p>${esc(t.zusammenfassung) || "Keine Zusammenfassung."}</p>
<p class="klein">Bei Rückfragen wenden Sie sich bitte an Ihre Hausverwaltung und nennen Sie die Meldungsnummer.</p>
</main></body></html>`;
  return html(body);
}

async function readJson(req) {
  const len = Number(req.headers.get("content-length") || 0);
  if (len > 1024 * 1024) return [null, "zu_gross"];
  const raw = await req.text();
  if (raw.length > 1024 * 1024) return [null, "zu_gross"];
  try { return [JSON.parse(raw), null]; } catch { return [null, "kein_json"]; }
}

function apiFehler(marker) {
  if (marker === "auth") return json({ fehler: ["API-Schlüssel fehlt oder falsch (Header X-API-Key oder Authorization: Bearer)."] }, 401);
  if (marker === "zu_gross") return json({ fehler: ["Body zu groß (max. 1 MB)."] }, 413);
  return json({ fehler: ["Body ist kein gültiges JSON."] }, 400);
}

async function apiTicket(req) {
  if (!apiKeyOk(req)) return apiFehler("auth");
  const [d, marker] = await readJson(req);
  if (marker) return apiFehler(marker);
  const [c, fehler] = validiereTicket(d);
  if (fehler.length) return json({ fehler }, 422);
  const id = await withTx((q) => createTicket(q, c, baseOf(req)));
  const t = await one(sql, "SELECT t.*, f.name AS firma_name FROM tickets t LEFT JOIN firmen f ON f.id=t.firma_id WHERE t.id=$1", [id]);
  const n = Number((await sql("SELECT COUNT(*) AS n FROM anfragen WHERE ticket_id=$1", [id]))[0].n);
  return json({
    id, status: t.status, zugewiesene_firma: t.firma_name, informiert: Boolean(Number(t.informiert)),
    anfrage_entwuerfe: n, hinweis: t.hinweis, statusseite: statusLink(req, t.token),
  }, 201);
}

async function apiFind(req) {
  if (!apiKeyOk(req)) return apiFehler("auth");
  const [d, marker] = await readJson(req);
  if (marker) return apiFehler(marker);
  const [out, fehler] = await withTx((q) => findContractor(q, d));
  if (fehler.length) return json({ fehler }, 422);
  return json(out, 200);
}

async function readForm(req) {
  const raw = await req.text();
  return Object.fromEntries(new URLSearchParams(raw));
}

const ROUTES = [
  ["GET", /^\/healthz$/, async () => text("ok")],
  ["POST", /^\/api\/tickets$/, apiTicket],
  ["POST", /^\/api\/find-contractor$/, apiFind],
  ["GET", /^\/$/, seiteDashboard],
  ["GET", /^\/ticket\/(\d+)$/, (req, id) => seiteTicket(req, Number(id))],
  ["POST", /^\/ticket\/(\d+)\/status$/, async (req, id) => {
    const f = await readForm(req);
    if (!STATI.includes(f.status || "") || !(await one(sql, "SELECT 1 AS ok FROM tickets WHERE id=$1", [Number(id)]))) return nichtGefunden();
    await sql("UPDATE tickets SET status=$1 WHERE id=$2", [f.status, Number(id)]);
    return redirect(`/ticket/${id}`, `Status gesetzt: ${f.status}`);
  }],
  ["POST", /^\/ticket\/(\d+)\/firma$/, async (req, id) => {
    const f = await readForm(req);
    if (!(await one(sql, "SELECT 1 AS ok FROM tickets WHERE id=$1", [Number(id)]))) return nichtGefunden();
    if (f.firma_id) {
      if (!(await one(sql, "SELECT 1 AS ok FROM firmen WHERE id=$1", [Number(f.firma_id)]))) return nichtGefunden();
      await sql("UPDATE tickets SET firma_id=$1, informiert=0 WHERE id=$2", [Number(f.firma_id), Number(id)]);
    } else await sql("UPDATE tickets SET firma_id=NULL, informiert=0 WHERE id=$1", [Number(id)]);
    return redirect(`/ticket/${id}`, "Firma gespeichert. Der Status wurde nicht verändert.");
  }],
  ["POST", /^\/ticket\/(\d+)\/zuordnen$/, async (req, id) => {
    if (!(await one(sql, "SELECT 1 AS ok FROM tickets WHERE id=$1", [Number(id)]))) return nichtGefunden();
    const hin = await withTx((q) => zuordnen(q, Number(id), baseOf(req)));
    return redirect(`/ticket/${id}`, "Neu zugeordnet." + (hin ? " " + hin : ""));
  }],
  ["POST", /^\/anfrage\/(\d+)\/freigeben$/, async (req, aid) => {
    const a = await one(sql, "SELECT a.*, f.email FROM anfragen a JOIN firmen f ON f.id=a.firma_id WHERE a.id=$1", [Number(aid)]);
    if (!a) return nichtGefunden();
    if (Number(a.freigegeben)) return redirect(`/ticket/${a.ticket_id}`, "Bereits freigegeben.");
    if (!a.email) return redirect(`/ticket/${a.ticket_id}`, "Freigabe nicht möglich: Firma hat keine E-Mail-Adresse.");
    await sql("UPDATE anfragen SET freigegeben=1, freigegeben_am=$1 WHERE id=$2", [jetzt(), Number(aid)]);
    await sql("UPDATE tickets SET status='Angebote angefragt' WHERE id=$1 AND status='neu'", [a.ticket_id]);
    return redirect(`/ticket/${a.ticket_id}`, "Als versendet markiert. Es wurde keine E-Mail tatsächlich gesendet.");
  }],
  ["POST", /^\/anfrage\/(\d+)\/empfaenger$/, async (req, aid) => {
    const f = await readForm(req);
    const a = await one(sql, "SELECT * FROM anfragen WHERE id=$1", [Number(aid)]);
    const firma = await one(sql, "SELECT * FROM firmen WHERE id=$1", [Number(f.firma_id)]);
    if (!a || !firma) return nichtGefunden();
    if (Number(a.freigegeben)) return redirect(`/ticket/${a.ticket_id}`, "Freigegebene Anfragen lassen sich nicht ändern.");
    const t = await one(sql, "SELECT * FROM tickets WHERE id=$1", [a.ticket_id]);
    const [betreff, mail] = mailBauen(t, firma, baseOf(req));
    await sql("UPDATE anfragen SET firma_id=$1, betreff=$2, text=$3 WHERE id=$4", [firma.id, betreff, mail, Number(aid)]);
    return redirect(`/ticket/${a.ticket_id}`, "Empfänger geändert, Mail neu erzeugt.");
  }],
  ["GET", /^\/status\/([A-Za-z0-9_\-]+)$/, (req, tok) => seiteMieter(req, tok)],
  ["GET", /^\/firmen$/, seiteFirmen],
  ["GET", /^\/firmen\/neu$/, async (req) => html(layout("Neue Firma", firmaFormular(null, "", "/firmen/neu", "Neue Firma"), "firmen", new URL(req.url).searchParams.get("msg") || ""))],
  ["POST", /^\/firmen\/neu$/, async (req) => {
    const f = await readForm(req);
    const fehler = firmaPruefen(f);
    if (fehler) return html(layout("Neue Firma", firmaFormular(f, fehler, "/firmen/neu", "Neue Firma"), "firmen", ""), 422);
    await sql("INSERT INTO firmen (name, gewerk, telefon, email, bezirke, notdienst, stamm) VALUES ($1,$2,$3,$4,$5,$6,$7)", firmaFelder(f));
    return redirect("/firmen", "Firma angelegt.");
  }],
  ["GET", /^\/firmen\/import$/, async (req) => seiteImport(req)],
  ["POST", /^\/firmen\/import$/, async (req) => postImport(req)],
  ["GET", /^\/firmen\/(\d+)$/, async (req, id) => {
    const r = await one(sql, "SELECT * FROM firmen WHERE id=$1", [Number(id)]);
    if (!r) return nichtGefunden();
    return html(layout(r.name, firmaFormular(r, "", `/firmen/${id}`, "Firma bearbeiten"), "firmen", new URL(req.url).searchParams.get("msg") || ""));
  }],
  ["POST", /^\/firmen\/(\d+)$/, async (req, id) => {
    if (!(await one(sql, "SELECT 1 AS ok FROM firmen WHERE id=$1", [Number(id)]))) return nichtGefunden();
    const f = await readForm(req);
    const fehler = firmaPruefen(f);
    if (fehler) return html(layout("Firma bearbeiten", firmaFormular(f, fehler, `/firmen/${id}`, "Firma bearbeiten"), "firmen", ""), 422);
    await sql("UPDATE firmen SET name=$1, gewerk=$2, telefon=$3, email=$4, bezirke=$5, notdienst=$6, stamm=$7 WHERE id=$8", [...firmaFelder(f), Number(id)]);
    return redirect("/firmen", "Firma gespeichert.");
  }],
  ["POST", /^\/firmen\/(\d+)\/stamm$/, async (req, id) => {
    const rows = await sql("UPDATE firmen SET stamm = 1 - stamm WHERE id=$1 RETURNING id", [Number(id)]);
    if (!rows.length) return nichtGefunden();
    return redirect("/firmen", "Stammhandwerker-Markierung geändert.");
  }],
];

function seiteImport(req, ergebnis, fehler) {
  const url = new URL(req.url);
  let res = fehler ? `<div class="warnung">${esc(fehler)}</div>` : "";
  if (ergebnis) {
    res = `<div class="karte"><h2>Ergebnis</h2><ul>
<li>Neu angelegt: <strong>${ergebnis.neu}</strong></li>
<li>Als Doppelte übersprungen (gleicher Name und gleiche Telefonnummer): ${ergebnis.doppelt}</li>
<li>Als geschlossen markiert und übersprungen: ${ergebnis.geschlossen}</li>
<li>Ohne Namen übersprungen: ${ergebnis.ohne_name}</li>
<li>Davon ohne E-Mail-Adresse angelegt: ${ergebnis.ohne_email}</li></ul>
<p><a href="/firmen">Zur Firmenliste</a></p></div>`;
  }
  const body = `<h1>Firmen per CSV importieren</h1>${res}
<form method="post" action="/firmen/import" enctype="multipart/form-data" class="formular">
<label>CSV-Datei vom Apify Google Maps Scraper<input type="file" name="datei" accept=".csv,text/csv" required></label>
<div class="aktionen"><button class="primaer">Importieren</button></div></form>
<h2>Was beim Import passiert</h2>
<ul class="text"><li>Gelesen werden die Spalten <code>title</code>, <code>categoryName</code>, <code>phone</code>, <code>postalCode</code> und, falls vorhanden, <code>email</code>.</li>
<li>Importierte Firmen sind kein Stammhandwerker und ohne Notdienst.</li>
<li>Als Bezirk wird die PLZ des Firmenstandorts eingetragen.</li></ul>`;
  return html(layout("CSV-Import", body, "import", url.searchParams.get("msg") || ""));
}

async function postImport(req) {
  const type = req.headers.get("content-type") || "";
  if (!type.includes("multipart/form-data")) return seiteImport(req, null, "Keine Datei übermittelt.");
  const len = Number(req.headers.get("content-length") || 0);
  if (len > 8 * 1024 * 1024) return seiteImport(req, null, "Die Datei ist zu groß.");
  const form = await req.formData();
  const file = form.get("datei");
  if (!file || typeof file === "string") return seiteImport(req, null, "Die Datei ist leer oder fehlt.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (!bytes.length) return seiteImport(req, null, "Die Datei ist leer oder fehlt.");
  let zeilen;
  try { zeilen = parseCsv(bytes); } catch (error) { return seiteImport(req, null, `CSV konnte nicht gelesen werden: ${error.message}`); }
  if (!zeilen.length) return seiteImport(req, null, "Die CSV enthält keine Datenzeilen.");
  const stat = await withTx((q) => csvImport(q, zeilen));
  return seiteImport(req, stat, "");
}

function locked() {
  const extra = published() && !(process.env.DASHBOARD_PASSWORD || "")
    ? " Das Passwort für das Büro ist noch nicht hinterlegt."
    : "";
  return text("Anmeldung erforderlich." + extra, 401, { "WWW-Authenticate": 'Basic realm="Hausverwaltung", charset="UTF-8"' });
}

export async function handle(req) {
  const url = new URL(req.url);
  const path = url.pathname.replace(/\/$/, "") || "/";
  try {
    if (!(path === "/healthz")) await ensureReady();
    const offen = path === "/api/tickets" || path === "/api/find-contractor" || path.startsWith("/status/") || path === "/healthz";
    if (!offen && !dashboardOk(req)) return locked();
    if (req.method === "POST" && !path.startsWith("/api/") && !sameOrigin(req)) {
      return text("Diese Aktion ist nur aus der Anwendung selbst erlaubt.", 403);
    }
    let gefunden = false;
    for (const [method, rx, fn] of ROUTES) {
      const m = path.match(rx);
      if (!m) continue;
      if (method !== req.method) { gefunden = true; continue; }
      return await fn(req, ...m.slice(1));
    }
    if (gefunden) return text("Methode nicht erlaubt", 405);
    return nichtGefunden();
  } catch (error) {
    console.error(error instanceof Error ? error.message : "Fehler");
    if (path.startsWith("/api/")) return json({ fehler: ["Interner Fehler."] }, 500);
    return html("<h1>Interner Fehler</h1><p>Bitte die Seite neu laden.</p>", 500);
  }
}
