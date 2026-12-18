import { createHash, timingSafeEqual } from "node:crypto";

export function published() {
  return (process.env.CURSOR_APP_ID || "").trim() !== "";
}

export function sameSecret(got, want) {
  const a = createHash("sha256").update(String(got), "utf8").digest();
  const b = createHash("sha256").update(String(want), "utf8").digest();
  return timingSafeEqual(a, b);
}

export function apiKeyOk(req) {
  const key = process.env.TICKET_API_KEY || "";
  if (!key) return !published();
  let sent = req.headers.get("x-api-key") || "";
  if (!sent) {
    const auth = req.headers.get("authorization") || "";
    if (auth.toLowerCase().startsWith("bearer ")) sent = auth.slice(7);
  }
  return sameSecret(sent, key);
}

export function dashboardOk(req) {
  const password = process.env.DASHBOARD_PASSWORD || "";
  if (!password) return !published();
  const auth = req.headers.get("authorization") || "";
  if (!auth.toLowerCase().startsWith("basic ")) return false;
  let decoded = "";
  try {
    decoded = Buffer.from(auth.slice(6).trim(), "base64").toString("utf8");
  } catch {
    return false;
  }
  const split = decoded.indexOf(":");
  const got = split === -1 ? "" : decoded.slice(split + 1);
  return sameSecret(got, password);
}

export function sameOrigin(req) {
  const site = (req.headers.get("sec-fetch-site") || "").toLowerCase();
  if (site === "same-origin" || site === "none") return true;
  if (site) return false;
  const origin = req.headers.get("origin");
  return Boolean(origin) && origin !== "null";
}
