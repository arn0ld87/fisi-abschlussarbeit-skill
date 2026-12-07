# FISI-Oberfläche für den Skill `abschlussarbeit`

Lokales Python-Programm, das eine Web-Oberfläche im Browser öffnet. Es macht die neun Modi des Skills (`/fisi-plan` bis `/fisi-export`) per Menü bedienbar und startet die lokalen Prüfskripte des Skills ohne KI.

Nur Python-Standardbibliothek, keine Pakete nötig.

## Starten

```bash
# aus dem Repo-Root; --project ist der Ordner mit deinen Unterlagen (nie der Skill-Ordner)
python3 gui/fisi-gui.py --project ~/Projekte/mein-ihk-projekt
```

Der Browser öffnet sich mit `http://127.0.0.1:<port>/#t=<token>`. Beenden mit Strg+C.

| Option | Bedeutung |
|---|---|
| `--project DIR` | Projektordner mit Antrag, Doku, CSV (Standard: aktueller Ordner) |
| `--skill DIR` | Skill-Ordner (Standard: `../abschlussarbeit`, sonst `~/.claude/skills/abschlussarbeit`) |
| `--port N` | fester Port (Standard: frei) |
| `--no-browser` | Browser nicht automatisch öffnen |

Umgebungsvariable `FISI_CLAUDE_BIN` setzt den Pfad zu `claude`, falls es nicht im `PATH` liegt.

## Was die Oberfläche macht

- **Mit Claude starten:** ruft Claude Code headless auf (`claude -p … --output-format stream-json`), mit dem Text aus `abschlussarbeit/commands/fisi-<modus>.md` als Prompt. Datei und Anliegen ersetzen `$ARGUMENTS`. Ausgabe erscheint fortlaufend; danach kann man im selben Gespräch antworten (`--resume`), z. B. im Fachgespräch.
- **Berechtigung:** „nur lesen“ erlaubt `Read`, `Glob`, `Grep`, `Skill` und die Skill-Skripte; „Dateien ändern“ zusätzlich `Edit`/`Write` mit `--permission-mode acceptEdits`. Gearbeitet wird im Projektordner, der Skill-Ordner kommt über `--add-dir` dazu.
- **Prompt anzeigen/kopieren:** für die Nutzung ohne lokales `claude` (z. B. in claude.ai).
- **Lokale Prüfung ohne KI:** `check_doc.py`, `check_antrag.py`, `wirtschaftlichkeit.py` (Amortisation, NWA, Kosten, TCO, Strom) und `export.sh`. Der Exit-Code wird nach dem Vertrag aus `AGENTS.md` erklärt (0 heißt nie „bestanden“, 2 heißt „nichts geprüft“).

## Sicherheit

- Server lauscht nur auf `127.0.0.1`; fremde `Host`-Header werden abgewiesen (DNS-Rebinding).
- Jede API-Anfrage braucht das Zufallstoken aus der Startadresse (steht im URL-Fragment, landet also nicht in Logs).
- Dateipfade müssen im Projektordner liegen; Skripte laufen ohne Shell mit Argumentliste.
- Der Projektordner darf nicht im Skill-Ordner liegen (Regel aus `abschlussarbeit/AGENTS.md`).

## Tests

```bash
python3 gui/tests/test_gui.py
```

Die HTTP-Tests nutzen ein Fake-`claude`; es entstehen keine Kosten.
