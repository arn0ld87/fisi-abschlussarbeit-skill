# fisi-abschlussarbeit-skill

> [!IMPORTANT]
> **Umgezogen:** Skill und Oberfläche werden jetzt im Repository [FiSi_GUI](https://github.com/arn0ld87/FiSi_GUI) gepflegt. Dort liegen die aktuellen Versionen: der Skill in [`facharbeit/abschlussarbeit`](https://github.com/arn0ld87/FiSi_GUI/tree/main/facharbeit/abschlussarbeit), die Oberfläche in [`facharbeit/gui`](https://github.com/arn0ld87/FiSi_GUI/tree/main/facharbeit/gui). Dieses Repository bleibt auf dem Stand 1.5.3 und bekommt keine Updates mehr. Fehler und Wünsche bitte [dort melden](https://github.com/arn0ld87/FiSi_GUI/issues).
>
> Neu installieren und starten:
>
> ```bash
> git clone https://github.com/arn0ld87/FiSi_GUI.git
> cd FiSi_GUI
> ln -sfn "$PWD/facharbeit/abschlussarbeit" ~/.claude/skills/abschlussarbeit
> python3 facharbeit/gui/fisi-gui.py --project ~/Projekte/mein-ihk-projekt
> ```

Claude-Skill `abschlussarbeit` und eine lokale Web-Oberfläche dafür. Beides begleitet Fachinformatiker/-innen Systemintegration bei Projektantrag, Projektdokumentation, Präsentation und Fachgespräch. Die geprüften Vorgaben stammen von der IHK zu Leipzig; für andere Kammern gelten nur die Verordnung und die allgemeinen Grundsätze.

Der Skill erfindet keine Projekte, Messwerte oder Belege. Fehlendes markiert er als Platzhalter. Alle Bewertungen sind Simulationen zur Vorbereitung und keine Aussage der IHK.

## Inhalt

| Pfad | Inhalt |
|---|---|
| `abschlussarbeit/` | Der Skill: `SKILL.md`, zwölf Modi, Referenzen, Vorlagen, Prüfskripte und Tests. Details in `abschlussarbeit/README.md`. |
| `gui/` | Lokale Oberfläche im Browser, nur Python-Standardbibliothek. Details in `gui/README.md`. |

## Schnellstart

Voraussetzung ist Python 3.10 oder neuer. Für die Läufe mit Claude braucht es zusätzlich Claude Code.

```bash
git clone https://github.com/arn0ld87/fisi-abschlussarbeit-skill.git
cd fisi-abschlussarbeit-skill

# Skill für Claude Code installieren
ln -s "$PWD/abschlussarbeit" ~/.claude/skills/abschlussarbeit

# Oberfläche starten; --project ist der Ordner mit deinen Unterlagen
python3 gui/fisi-gui.py --project ~/Projekte/mein-ihk-projekt
```

Die lokalen Prüfungen laufen auch ohne Claude:

```bash
python3 abschlussarbeit/scripts/check_antrag.py antrag.md
python3 abschlussarbeit/scripts/check_doc.py doku.md --min-pages 15 --max-pages 25
```

## Tests

```bash
python3 abschlussarbeit/tests/test_scripts.py
python3 gui/tests/test_gui.py
```

## Was hier fehlt

- Die Oberfläche bietet neun der zwölf Modi an. `/fisi-antrag`, `/fisi-style` und `/fisi-check` gibt es bisher nur als Slash-Command.
- Zwei Unterlagen aus `abschlussarbeit/research/` liegen nicht in diesem Repo: der Browser-Ausdruck des Merkblatts MB 04-111 und der Wortlaut der Prüfer-Checkliste für Projektanträge (dort steht nur ein Hinweis). Beides sind Unterlagen der IHK zu Leipzig. Die Fundstellen stehen in `abschlussarbeit/research/quellen.md`.
- Das Laufarchiv der Modellläufe (`tests/runs/`) ist nicht enthalten.

## Lizenz

MIT, siehe `LICENSE`. Du darfst alles damit machen, solange der Urheberhinweis erhalten bleibt.

Ausnahme: Die Schrift Carlito in `abschlussarbeit/assets/fonts/` steht unter der SIL Open Font License, siehe `OFL-Carlito.txt` im selben Ordner.
