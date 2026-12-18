#!/usr/bin/env python3
"""Bricht ab, wenn ein Key im Code steht oder .env nicht geschuetzt ist. Vor jedem Push ausfuehren."""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUSTER = [
    re.compile(r"apify_api_[A-Za-z0-9]{16,}"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{12,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{24,}"),
    re.compile(r"(?i)(APIFY|OLOSTEP|MAZED|TICKET_API|DASHBOARD|API)[A-Z_]*(KEY|TOKEN|PASSWORD)\s*[:=]\s*[\"']?(?!os\.environ|environ|os\.getenv)[A-Za-z0-9_\-./+]{12,}"),
]
BINAER = (".png", ".jpg", ".jpeg", ".webp", ".db", ".pyc")


def dateien():
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.split("\n")
        return [f for f in out if f]
    except Exception:
        res = []
        for d, ds, fs in os.walk(ROOT):
            ds[:] = [x for x in ds if x not in (".git", "__pycache__", "output")]
            res += [os.path.relpath(os.path.join(d, f), ROOT) for f in fs]
        return res


def pruefe():
    probleme = []
    gi = os.path.join(ROOT, ".gitignore")
    if not os.path.isfile(gi) or ".env" not in [z.strip() for z in open(gi, encoding="utf-8")]:
        probleme.append(".gitignore enthält .env nicht")
    for f in dateien():
        base = os.path.basename(f)
        if base == ".env" or (base.endswith(".env") and base != ".env.example"):
            probleme.append(f"{f}: Datei mit Keys darf nicht ins Repo")
            continue
        if f.endswith(BINAER) or f == "scripts/check-secrets.py":
            continue
        try:
            text = open(os.path.join(ROOT, f), encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        for n, zeile in enumerate(text.split("\n"), 1):
            for m in MUSTER:
                if m.search(zeile):
                    probleme.append(f"{f}:{n}: sieht nach einem Key aus")
    return probleme


if __name__ == "__main__":
    p = pruefe()
    for x in p:
        print("FEHLER", x, file=sys.stderr)
    print("Keine Keys gefunden." if not p else f"{len(p)} Problem(e).")
    sys.exit(1 if p else 0)
