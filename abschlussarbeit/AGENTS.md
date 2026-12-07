# AGENTS.md

Pflegeanleitung für Agenten, die an diesem Repository arbeiten. `CLAUDE.md` verweist nur hierher.

## Was das ist

Quelle des Skills `abschlussarbeit` (FISI-Facharbeit und IHK-Projekt, IHK zu Leipzig). `~/.claude/skills/abschlussarbeit` ist ein Symlink auf dieses Verzeichnis: **Jede Änderung hier ist sofort live** in allen Sitzungen, die den Skill laden. Sprache aller Inhalte: Deutsch.

## Befehle

```bash
python3 tests/test_scripts.py                          # alle Skript-Regressionstests (unittest); die Typst-Tests brauchen TYPST=<pfad> oder typst im PATH, sonst werden sie übersprungen
python3 tests/test_scripts.py CheckDoc.test_formmaengel # einzelner Test (Klasse.Methode)
python3 scripts/check_antrag.py <antrag> [--max-stunden N] [--strict] [--json]
python3 scripts/check_doc.py <doku> [--min-pages N] [--max-pages N] [--strict] [--json]
python3 scripts/wirtschaftlichkeit.py amort --investition 3710 --einsparung 385 --laufend 14.02
python3 scripts/wirtschaftlichkeit.py nwa examples/beispiel1-nwa.csv
scripts/export.sh <datei.md> pdf|docx|html              # braucht pandoc; PDF über Typst (TYPST=<pfad>, ANTRAG_PDF/NACHWEIS_PDF binden PDFs ein), FORCE=1 ersetzt Ausgabe
python3 scripts/gen_commands.py [--check]   # commands/ aus modes/ erzeugen bzw. prüfen
python3 scripts/check_pdf.py <datei.pdf> [--quelle datei.md] [--max-mb N] [--strict] [--json]
scripts/dist.sh                                         # Upload-Paket ../abschlussarbeit.zip (ohne Laufarchiv, Caches, Git)
```

Externe Werkzeuge nur für Nicht-Markdown-Eingaben: `pandoc` (DOCX/ODT/RTF/HTML), `pdftotext` aus poppler (PDF mit Textebene).

## Architektur

- `SKILL.md` ist der Einstieg (Frontmatter mit `name`/`description` steuert das Triggern) und enthält nur Modus und Zweck. Ablauf und Ladeliste jedes Modus stehen ausschließlich in `modes/<name>.md` (eine Pflegestelle).
- `commands/fisi-*.md` werden mit `python3 scripts/gen_commands.py` aus den Modusdateien erzeugt und nicht von Hand geändert; nach jeder Änderung an einer Kopfzeile in `modes/` neu erzeugen (ein Test prüft die Gleichheit).
- `references/ihk-anforderungen.md` ist die einzige Quelle für IHK-Zahlen und -Fristen, jeweils mit Status V / V (soll) / P / E / A / NV. `references/antragspruefung-leipzig.md` enthält den Leipziger Beanstandungskatalog (P-A/P-H). Rohquellen dazu liegen in `research/`; neue Vorgaben kommen nur mit Fundstelle und Status hinein.
- `scripts/`: `check_antrag.py` und `check_doc.py` teilen sich den Lader `_textload.py` (Formatkonvertierung). **Exit-Code-Vertrag** (in den Tests festgeschrieben): 0 = keine Befunde der geprüften Art, nie „bestanden“; 1 = Befund (bei `check_doc.py` nur mit `--strict`); 2 = nichts geprüft (Datei fehlt, Format oder Konverter fehlt, PDF ohne Textebene). `--json` liefert `exit_code`, `profil`, `quelle` und Befunde mit `kategorie`. `export.sh` setzt PDF über `assets/pandoc-fisi.typ` und `assets/fisi.typ` (Gestaltung, Regeln in `references/gestaltung.md`); `check_pdf.py` folgt demselben Exit-Code-Vertrag.
- `templates/` (ausfüllbare Vorlagen) und `examples/` (vier ausdrücklich **fiktive** Lernbeispiele) dienen als Muster; `tests/test_scripts.py` prüft, dass die Beispiele keine Summenfehler oder Geheimnisse enthalten.
- `evals/evals.json` (Szenarien mit Prüfkriterien) und `evals/trigger.json` (Trigger-Set). Die Ergebnisse der Läufe liegen in `tests/runs/<szenario>/`, die Auswertung in `tests/TESTBERICHT.md`.

## Pflegeregeln (aus README)

- Nach Skriptänderungen `python3 tests/test_scripts.py` ausführen.
- Nach größeren Änderungen an `SKILL.md` oder den Referenzen die Szenarien aus `evals/evals.json` erneut laufen lassen und `tests/TESTBERICHT.md` fortschreiben; Versionseintrag in `CHANGELOG.md`.
- Die Grundsätze des Skills (nichts erfinden, Platzhalter `[[OFFEN|NACHWEIS|QUELLE|PRÜFEN: …]]`, Vorgaben nur mit Beleg) gelten auch für Änderungen an Referenzen und Beispielen.

## Nicht Teil des Skills

- Der Skill-Ordner enthält keine Projekte. Probeläufe und Arbeitsmaterial des Nutzers liegen außerhalb, in einem eigenen Projektordner neben dem Skill.
- Das Paket entsteht nur über `scripts/dist.sh`, nie über ein von Hand getipptes `zip`.
- Arbeitsbranch statt `main`: `~/.claude/skills/abschlussarbeit` zeigt auf dieses Verzeichnis, der ausgecheckte Stand ist also sofort in allen Sitzungen wirksam.
