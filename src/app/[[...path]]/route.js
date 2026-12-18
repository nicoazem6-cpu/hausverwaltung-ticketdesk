import { handle } from "../../lib/server.js";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export function GET(req) {
  return handle(req);
}

export function POST(req) {
  return handle(req);
}
