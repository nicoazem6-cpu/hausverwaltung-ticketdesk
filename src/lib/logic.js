export const ARTEN = {
  kleinreparatur: "Kleinreparatur",
  notfall: "Notfall",
  groessere_arbeit: "Größere Arbeit",
};
export const DRINGLICHKEITEN = ["Notfall", "dringend", "normal"];
export const STATI = ["neu", "Firma beauftragt", "Angebote angefragt", "erledigt"];
export const GEWERKE = {
  "Sanitär": ["sanitaer", "installat", "klempner", "heizung", "gas", "wasser", "rohr", "therme", "boiler", "abfluss", "wc", "armatur", "leitung", "siphon", "feucht"],
  Elektro: ["elektr", "strom", "sicherung", "steckdose", "licht", "schalter"],
  "Schlüsseldienst": ["schluessel", "schloss", "schlosser"],
  Maler: ["maler", "anstrich", "schimmel"],
  Glaser: ["glaser", "glas", "verglasung"],
  Dach: ["dach", "spengler"],
  Tischler: ["tischler", "fenster", "schreiner"],
};
export const REAKTION = {
  Notfall: "innerhalb von 2 Stunden",
  dringend: "heute",
  normal: "innerhalb von 2 Werktagen",
};
export const KEIN_STAMM = "Für dieses Gewerk und diesen Bezirk ist kein Stammhandwerker hinterlegt. Sagen Sie dem Mieter, dass sich die Hausverwaltung meldet. Nennen Sie keine Firma.";
export const KEIN_GEWERK = "Die Kategorie lässt sich keinem Gewerk zuordnen. Es gibt deshalb keinen Stammhandwerker. Sagen Sie dem Mieter, dass sich die Hausverwaltung meldet. Nennen Sie keine Firma.";

export const VERWALTUNG = process.env.VERWALTUNG_NAME || "Ihre Hausverwaltung";

export function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function schluessel(s) {
  s = String(s ?? "").trim().toLowerCase();
  for (const [a, b] of [["ä", "ae"], ["ö", "oe"], ["ü", "ue"], ["ß", "ss"]]) s = s.split(a).join(b);
  return s.replace(/[^a-z0-9]+/g, " ").trim();
}

export function jetzt() {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/Vienna", hour12: false,
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit",
  }).formatToParts(new Date());
  const g = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  return `${g.year}-${g.month}-${g.day} ${g.hour}:${g.minute}:${g.second}`;
}

export function zeitAnzeige(s) {
  const m = String(s || "").match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})/);
  return m ? `${m[3]}.${m[2]}.${m[1]} ${m[4]}:${m[5]}` : (s || "");
}

export function gewerkVon(text) {
  const tokens = schluessel(text).split(" ").filter(Boolean);
  for (const [gewerk, woerter] of Object.entries(GEWERKE)) {
    for (const t of tokens) {
      if (woerter.some((w) => t.startsWith(w))) return gewerk;
    }
  }
  return null;
}

export function bezirkTokens(text) {
  const out = new Set();
  for (const m of String(text || "").match(/\d+/g) || []) {
    const n = Number(m);
    if (m.length === 4 && n >= 1010 && n <= 1230 && n % 10 === 0) out.add(String(Math.floor(n / 10) % 100));
    else if (m.length === 4) out.add(m);
    else if (n >= 1 && n <= 23) out.add(String(n));
  }
  return out;
}

export function ticketBezirk(adresse, angabe) {
  if (angabe) return bezirkTokens(angabe);
  const plz = String(adresse || "").match(/\b(\d{4})\b/);
  if (plz) return bezirkTokens(plz[1]);
  const punkt = String(adresse || "").match(/(?:^|[\s,])(\d{1,2})\s*\./);
  if (punkt && Number(punkt[1]) >= 1 && Number(punkt[1]) <= 23) return new Set([String(Number(punkt[1]))]);
  return new Set();
}

export function firmaDeckt(firma, tokens) {
  if (schluessel(firma.bezirke).split(" ").includes("alle")) return true;
  for (const t of bezirkTokens(firma.bezirke)) if (tokens.has(t)) return true;
  return false;
}

export function istNotfall(t) {
  return t.art === "notfall" || t.dringlichkeit === "Notfall";
}

export function artEffektiv(art, dringlichkeit) {
  return dringlichkeit === "Notfall" ? "notfall" : art;
}

export function gewerkErmitteln(kategorie, gewerk = "") {
  return String(gewerk || "").trim() || gewerkVon(kategorie) || "";
}

export function reaktionszeitSatz(dringlichkeit, name) {
  return `Der Stammhandwerker ${name} meldet sich ${REAKTION[dringlichkeit] || REAKTION.normal}.`;
}

export function validUrl(u) {
  try {
    const p = new URL(u);
    return (p.protocol === "http:" || p.protocol === "https:") && Boolean(p.host);
  } catch {
    return false;
  }
}

function clip(v, n) {
  return v == null ? "" : String(v).trim().slice(0, n);
}

export function boolVon(v) {
  if (typeof v === "boolean") return v;
  return ["ja", "true", "1", "yes", "j"].includes(schluessel(v));
}

export function artVon(v) {
  const k = schluessel(v);
  if (k.includes("notfall")) return "notfall";
  if (k.includes("klein")) return "kleinreparatur";
  if (k.includes("groe") || k.includes("gross")) return "groessere_arbeit";
  return null;
}

export function dringlichkeitVon(v) {
  return { notfall: "Notfall", dringend: "dringend", normal: "normal" }[schluessel(v)] || null;
}

export function pruefStatusVon(v) {
  const k = schluessel(v);
  if (["in ordnung", "ok", "okay", "i o"].includes(k)) return "in Ordnung";
  if (k === "auffaellig" || k === "auffallig") return "auffällig";
  if (k === "nicht erkennbar" || k === "unklar") return "nicht erkennbar";
  return null;
}

export function validiereTicket(d) {
  const fehler = [];
  if (!d || typeof d !== "object" || Array.isArray(d)) return [null, ["Der Body muss ein JSON-Objekt sein."]];
  const c = {};
  c.adresse = clip(d.adresse, 300);
  if (!c.adresse) fehler.push("adresse fehlt.");
  let stiege = clip(d.stiege, 30);
  if (["unbekannt", "nicht erkennbar", "keine", "keine stiege"].includes(schluessel(stiege))) stiege = "";
  if (c.adresse && stiege) c.adresse += `, Stiege ${stiege}`;
  c.art = artVon(d.art);
  if (!c.art) fehler.push("art fehlt oder ist ungültig (erlaubt: kleinreparatur, notfall, groessere_arbeit).");
  if (d.dringlichkeit == null || d.dringlichkeit === "") c.dringlichkeit = "normal";
  else {
    c.dringlichkeit = dringlichkeitVon(d.dringlichkeit);
    if (!c.dringlichkeit) fehler.push("dringlichkeit ungültig (erlaubt: Notfall, dringend, normal).");
  }
  for (const [f, n] of [["top", 50], ["name", 200], ["telefon", 60], ["sprache", 60], ["kategorie", 200], ["gewerk", 100], ["bezirk", 100], ["befund", 5000], ["geraet", 300], ["fehlercode", 100], ["zusammenfassung", 5000]]) {
    c[f] = clip(d[f], n);
  }
  if (!c.zusammenfassung) c.zusammenfassung = clip(d.zusammenfassung_deutsch, 5000);
  c.bereits_geloest = boolVon(d.bereits_geloest);
  let pp = d.pruefpunkte || [];
  if (typeof pp === "string") { // Mazed-Variablen kommen als Text an, z. B. "[]"
    try { pp = JSON.parse(pp) || []; } catch { fehler.push("pruefpunkte ist ein Text, aber kein gültiges JSON."); pp = []; }
  }
  if (pp && typeof pp === "object" && !Array.isArray(pp)) pp = Object.entries(pp).map(([punkt, status]) => ({ punkt, status }));
  if (!Array.isArray(pp)) {
    fehler.push("pruefpunkte muss eine Liste oder ein Objekt sein.");
    pp = [];
  }
  const punkte = [];
  pp.slice(0, 50).forEach((p, i) => {
    if (!p || typeof p !== "object") {
      fehler.push(`pruefpunkte[${i}] muss ein Objekt mit punkt und status sein.`);
      return;
    }
    const name = clip(p.punkt || p.name || p.pruefpunkt, 300);
    const st = pruefStatusVon(p.status);
    if (!name) fehler.push(`pruefpunkte[${i}]: punkt fehlt.`);
    if (!st) fehler.push(`pruefpunkte[${i}]: status ungültig (erlaubt: in Ordnung, auffällig, nicht erkennbar).`);
    let foto = clip(p.foto_url || p.foto, 2000);
    if (foto && !validUrl(foto)) {
      fehler.push(`pruefpunkte[${i}]: foto_url ist keine gültige http(s)-URL.`);
      foto = "";
    }
    if (name && st) {
      const eintrag = { punkt: name, status: st };
      if (foto) eintrag.foto = foto;
      punkte.push(eintrag);
    }
  });
  c.pruefpunkte = punkte;
  let fotos = d.fotos || [];
  if (typeof fotos === "string") fotos = [fotos];
  if (!Array.isArray(fotos)) {
    fehler.push("fotos muss eine Liste von URLs sein.");
    fotos = [];
  }
  const sauber = [];
  fotos.slice(0, 20).forEach((u, i) => {
    u = clip(u, 2000);
    if (!validUrl(u)) fehler.push(`fotos[${i}] ist keine gültige http(s)-URL.`);
    else sauber.push(u);
  });
  for (const p of punkte) {
    if (p.foto && !sauber.includes(p.foto) && sauber.length < 20) sauber.push(p.foto);
  }
  c.fotos = sauber;
  c.match_token = clip(d.match_token, 80);
  c.contractor_id = d.contractor_id == null || d.contractor_id === "" ? null : d.contractor_id;
  return [c, fehler];
}

export function waehleStamm(firmen, gewerk, tokens, notfall) {
  const passend = firmen.filter((f) => gewerkVon(f.gewerk) === gewerk);
  const stamm = passend.filter((f) => Number(f.stamm));
  const hinweise = [];
  let gewaehlt = null;
  if (notfall) {
    const stufe1 = stamm.filter((f) => Number(f.notdienst) && firmaDeckt(f, tokens));
    const stufe2 = stamm.filter((f) => Number(f.notdienst));
    if (stufe1.length) gewaehlt = stufe1[0];
    else if (stufe2.length) {
      gewaehlt = stufe2[0];
      const bez = [...tokens].sort((a, b) => Number(a) - Number(b)).join(", ") || "unbekannt";
      hinweise.push(`Stammhandwerker mit Notdienst liegt nicht im erkannten Bezirk (Bezirk ${bez}). Bitte telefonisch klären.`);
    }
  } else {
    const stufe1 = stamm.filter((f) => firmaDeckt(f, tokens));
    if (stufe1.length) gewaehlt = stufe1[0];
  }
  if (!gewaehlt) {
    const bz = [...tokens].sort((a, b) => Number(a) - Number(b)).join(", ") || "unbekannt";
    if (notfall) hinweise.push(`Kein Stammhandwerker mit Notdienst für ${gewerk} hinterlegt.`);
    else {
      if (!tokens.size) hinweise.push("Kein Bezirk bzw. keine PLZ erkannt.");
      hinweise.push(`Kein passender Stammhandwerker für ${gewerk} im Bezirk ${bz} gefunden. Bitte manuell zuweisen.`);
    }
  }
  return [gewaehlt, hinweise, passend];
}

export function fotoUrl(u, base) {
  return String(u).startsWith("/") ? base.replace(/\/$/, "") + u : u;
}

export function mailBauen(t, firma, base) {
  const z = ["Sehr geehrte Damen und Herren,", ""];
  const ort = t.adresse + (t.top ? `, Top ${t.top}` : "");
  z.push(`für das Objekt ${ort} bitten wir Sie um ein unverbindliches Angebot.`, "");
  z.push("Befund:", t.befund || t.zusammenfassung || "(kein Befund erfasst)");
  if (t.geraet || t.fehlercode) {
    z.push("");
    if (t.geraet) z.push(`Gerät: ${t.geraet}`);
    if (t.fehlercode) z.push(`Fehlercode: ${t.fehlercode}`);
  }
  const punkte = JSON.parse(t.pruefpunkte || "[]");
  if (punkte.length) {
    z.push("", "Geprüfte Punkte:");
    for (const p of punkte) z.push(`- ${p.punkt}: ${p.status}` + (p.foto ? ` (Foto: ${fotoUrl(p.foto, base)})` : ""));
  }
  const fotos = JSON.parse(t.fotos || "[]");
  z.push("");
  if (fotos.length) {
    z.push("Fotos:");
    for (const u of fotos) z.push(`- ${fotoUrl(u, base)}`);
  } else z.push("Fotos liegen nicht vor.");
  z.push("", "Bitte senden Sie Ihr Angebot als Antwort auf diese E-Mail. Einen Besichtigungstermin koordinieren wir gerne mit Ihnen.", "", "Freundliche Grüße", VERWALTUNG);
  const betreff = `Anfrage Angebot: ${t.kategorie || t.gewerk || "Arbeiten"}, ${t.adresse}`;
  return [betreff, z.join("\n")];
}
