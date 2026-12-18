# Arbeitsregeln für dieses Repo

1. Hole vor jeder Aufgabe zuerst den neuesten Stand aus GitHub (`git fetch origin`, dann den eigenen Branch aktualisieren).
2. Lies vor jeder Aufgabe `docs/PROJEKT.md`. Es ist die gemeinsame Wahrheit von Nico und Mateo.
3. Wenn etwas Wichtiges entschieden oder geändert wird, aktualisiere `docs/PROJEKT.md` (Abschnitt 13, Änderungsprotokoll, plus betroffene Abschnitte), committe und pushe.

Vor jedem Push: `python3 scripts/check-secrets.py` und `python3 -m unittest discover -s tests` müssen grün sein.
API-Keys gehören nur in `.env`, nie in Code, Doku oder Git-Historie.
