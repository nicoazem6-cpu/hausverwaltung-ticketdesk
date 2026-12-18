import { cpSync, mkdirSync, rmSync } from "node:fs";

rmSync("public/static", { recursive: true, force: true });
rmSync("public/demo", { recursive: true, force: true });
mkdirSync("public", { recursive: true });
cpSync("static", "public/static", { recursive: true });
cpSync("demo", "public/demo", { recursive: true });
