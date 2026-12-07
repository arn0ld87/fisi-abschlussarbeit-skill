#!/usr/bin/env python3
"""Erzeugt commands/fisi-<name>.md aus modes/<name>.md.

Aufruf:
  python3 scripts/gen_commands.py          schreibt alle Command-Dateien
  python3 scripts/gen_commands.py --check  schreibt nichts; Exit 1, wenn commands/ abweicht

Exit 2: eine Modusdatei hat keinen gültigen Kopf (nichts wird geschrieben).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODES = ROOT / "modes"
COMMANDS = ROOT / "commands"
FELDER = ("Zweck", "Eingabe", "Ohne Eingabe", "Lade")

VORLAGE = """---
description: {description}
argument-hint: {hint}
---

<!-- Erzeugt von scripts/gen_commands.py aus modes/{name}.md. Nicht von Hand ändern. -->
Nutze den Skill `abschlussarbeit` im Modus `/fisi-{name}`. Lies zuerst `SKILL.md` des Skills, dann `modes/{name}.md` (beide im Skill-Ordner, nicht im Arbeitsverzeichnis) und führe den Ablauf dort Schritt für Schritt aus.

Eingabe: $ARGUMENTS

Ist die Eingabe leer: {leer}. Wird eine Datei genannt, die es nicht gibt: das melden und nachfragen, nicht raten.
"""


def yaml_wert(text):
    if ":" in text or text.startswith(("[", "{", "&", "*", "!", "|", ">", "'", '"', "%", "@", "`", "#", "-", "?")):
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return text


def lies_kopf(pfad):
    name = pfad.stem
    zeilen = pfad.read_text(encoding="utf-8").splitlines()
    if not zeilen or zeilen[0].strip() != f"# /fisi-{name}":
        raise ValueError(f"{pfad.name}: Überschrift muss „# /fisi-{name}“ lauten")
    kopf = {}
    for z in zeilen[1:]:
        if re.match(r"\s*\d+\.\s", z) or z.startswith("## "):
            break
        for f in FELDER:
            if z.startswith(f + ":"):
                kopf.setdefault(f, z[len(f) + 1:].strip())
    fehlend = [f + ":" for f in FELDER if not kopf.get(f)]
    if fehlend:
        raise ValueError(f"{pfad.name}: Kopfzeile fehlt oder ist leer: {', '.join(fehlend)}")
    return kopf


def erzeuge(pfad):
    kopf = lies_kopf(pfad)
    return VORLAGE.format(
        name=pfad.stem,
        description=yaml_wert(f"{kopf['Zweck']} (Skill abschlussarbeit)"),
        hint=yaml_wert(kopf["Eingabe"]),
        leer=kopf["Ohne Eingabe"],
    )


def main(argv):
    check = "--check" in argv
    soll = {}
    try:
        for pfad in sorted(MODES.glob("*.md")):
            soll[f"fisi-{pfad.stem}.md"] = erzeuge(pfad)
    except ValueError as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    vorhanden = {p.name: p for p in COMMANDS.glob("fisi-*.md")} if COMMANDS.is_dir() else {}
    if check:
        probleme = []
        for n, text in soll.items():
            if n not in vorhanden:
                probleme.append(f"fehlt: commands/{n}")
            elif vorhanden[n].read_text(encoding="utf-8") != text:
                probleme.append(f"abweichend: commands/{n}")
        probleme += [f"überzählig: commands/{n}" for n in vorhanden if n not in soll]
        if probleme:
            print("commands/ entspricht nicht der Erzeugung (python3 scripts/gen_commands.py):", file=sys.stderr)
            print("\n".join(probleme), file=sys.stderr)
            return 1
        return 0
    COMMANDS.mkdir(exist_ok=True)
    for n, text in soll.items():
        (COMMANDS / n).write_text(text, encoding="utf-8")
    for n, p in vorhanden.items():
        if n not in soll:
            p.unlink()
    print(f"{len(soll)} Dateien in commands/ geschrieben")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
