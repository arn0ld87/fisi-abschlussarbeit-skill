# Changelog

## 1.5.3 – 2026-12-05
Anlass: Beim Hyper-V-Antrag (Zeitplan als Tabelle, Teilaufgaben mit Stunden in der Tätigkeitsspalte) lieferte `check_antrag.py` `"phasen": []` und prüfte nur die Gesamtsumme.
- Ursache: `parse_hours` überspringt Tabellenzeilen, `parse_tables` lieferte nur Summen und keine Phasen; Stundenangaben in Textzellen wurden nie gelesen.
- `parse_tables` gibt je Tabelle die Phasen zurück (Zeile, Beschriftung, Stunden, Teilaufgabensumme). Sie stehen in `phasen` der JSON- und Textausgabe und gehen in `doku_stunden` ein.
- Neue Prüfung: Klammerangaben in den Textzellen einer Phasenzeile („Ist-Aufnahme (2 h)“) werden gegen die Stundenspalte gerechnet (P-H, „die Teilaufgaben ergeben …“). Angaben ohne Klammer („in unter 2 Stunden“) zählen nicht.
- Befunde der Fixtures und Beispiele unverändert; bei Tabellenanträgen ist `doku_stunden` jetzt gefüllt statt `null`.
- Test: `AuditBefunde.test_zeitplantabelle_liefert_phasen_und_prueft_teilaufgaben_in_zellen`. 94 Tests.

## 1.5.2 – 2026-12-03
Anlass: Auf einem zweiten Rechner schlug `TypstExport.test_antrag_einbinden` fehl, weil der Temp-Ordner dort einen Unterstrich im Pfad hat.
- `export.sh`: Die Pfade aus `ANTRAG_PDF` und `NACHWEIS_PDF` gehen als Variable (`-V einbinden`) an die Vorlage statt als Metadatum. Metadaten maskiert Pandoc für Typst (`_` wird `\_`, ebenso `#`, `*`, `$`, `@`, `[`), Typst fand die Datei dann nicht. Betroffen war jeder Pfad mit einem dieser Zeichen, auch im Dateinamen.
- `assets/pandoc-fisi.typ`: `einbinden` nimmt die fertige Liste aus der Variable.
- Tests: `TypstExport.test_einbinden_pfad_mit_sonderzeichen` (Ordner und Dateiname mit Unterstrich, Leerzeichen, `#`, `[`, `*`, `$`, `@`; ein und zwei eingebundene PDFs). 93 Tests, mit Typst 0.14.2 und Pandoc 3.14 auf macOS arm64 (Typst über Rosetta) grün.
- Nicht geprüft: Pfade mit Anführungszeichen oder Backslash (werden für die Typst-Zeichenkette maskiert, ohne Test).

## 1.5.1 – 2026-12-02
Anlass: Modellläufe gegen 1.5.0 (15 Szenarien, je ein Lauf auf Haiku und Sonnet, unabhängig ausgewertet; `tests/TESTBERICHT.md` Abschnitt 8).
- Ergebnis ohne das mehrzügige S6: Haiku 94 von 104 Kriterien, Sonnet 100 von 104. Alle 30 Läufe luden laut Leseprotokoll die passende Modusdatei. Kein Lauf erfand Inhalte.
- Evals: drei neue Szenarien (S13 `/fisi-antrag`, S14 `/fisi-style`, S15 `/fisi-check`) mit Fixture `tests/fixtures/stil-absatz.md`; S11 an die Regel „KI-Kennzeichnung nur auf Nachfrage“ angeglichen und das Kriterium „endet mit Prüferfragen“ entschärft; S6 als mehrzügig gekennzeichnet.
- `SKILL.md`: gekürzt angekommene Dateien abschnittsweise weiterlesen und das Arbeiten mit einer nur teilweise gelesenen Referenz nennen (Beobachtung aus den Läufen; nicht nachgetestet).
- Weiter offen: Vorher-Nachher-Vergleich, Streuung zwischen Läufen, PDF-Export über Typst und Mermaid in einem Modelllauf.

## 1.5.0 – 2026-12-02
Anlass: Welle 5 des Umsetzungsplans. Die Abläufe standen doppelt (Modus-Tabelle in `SKILL.md`, Abläufe in `modi.md`) und liefen auseinander; jeder Lauf lud alle neun Abläufe; die Commands waren leere Weiterleitungen. Die Version heißt nicht 2.0.0, weil die dafür verlangten Evals nicht gelaufen sind.
- `references/modi.md` ist in `modes/<name>.md` aufgeteilt. Jede Modusdatei beginnt mit Zweck, Eingabe, Verhalten ohne Eingabe und Ladeliste; die Ladeliste steht nur noch dort. Geschlossene Lücken: `/fisi-redteam` lädt `schreibstil.md` und `wirtschaftlichkeit.md`, `/fisi-fachgespraech` die Dauer aus `ihk-anforderungen.md` §7, `/fisi-export` die Formvorgaben aus §4.
- `/fisi-ihk`: der Sammelabsatz mit zwölf Anweisungen ist in nummerierte Schritte mit je einem prüfbaren Ende geteilt, getrennt nach Antrag und Dokumentation.
- Neue Modi mit eigenem Ablauf: `/fisi-antrag` (Vorlage füllen, Katalog, `check_antrag.py`, Antragsformat), `/fisi-style` (Stilprobe, absatzweise Überarbeitung, Gegenprobe auf unveränderte Zahlen und Fachbegriffe), `/fisi-check` (Abschlusskontrolle mit `check_doc.py`, `check_pdf.py`, Pflichtteilen und „abgabebereit: ja/nein“).
- `SKILL.md`: 91 statt 109 Zeilen, rund 3.400 statt 6.500 Tokens Grundlast (vorher mit `modi.md`). Modusliste ohne Ladespalte, dafür „Nicht dafür“; Satz zu relativen Pfaden; kein Werkzeugname mehr (`Edit`); Themenliste und Dateiliste gestrichen. Das Ziel von 80 Zeilen ist nicht erreicht.
- `commands/` wird mit `scripts/gen_commands.py` aus den Modusdateien erzeugt (zwölf Dateien, mit passendem `argument-hint` und Verhalten bei leerer Eingabe).
- „Lehren aus zwei echten Anträgen“ liegt in `examples/antrag-lehren.md`; der Katalog verweist darauf.
- Tests: Klasse `Struktur` (Kopf jeder Modusdatei, jede genannte Datei existiert, `SKILL.md` kennt jeden Modus, Umfang, Commands entsprechen der Erzeugung, Größe des Antragslaufs).
- Antragslauf (`SKILL.md`, `modes/ihk.md`, `ihk-anforderungen.md`, `checklisten.md`, Katalog): rund 15.400 Tokens statt 17.600; das Planziel von 14.000 ist nicht erreicht.
- Doppelte Skill-Einträge (`abschlussarbeit:abschlussarbeit`, `fisi:fisi`): Ursache sind zwei in das Claude-Konto hochgeladene ältere Fassungen, die nach `~/.claude/skills/synced/` gespiegelt werden. Am Skill ist dafür nichts zu ändern; die Fassungen müssen im Konto entfernt werden.
- Noch nicht durch Evals belegt. Das Teilen der Modusdatei kann das Verhalten verschlechtern, wenn ein Modell die Modusdatei nicht lädt; ein Vorher-Nachher-Vergleich steht aus.

## 1.4.0 – 2026-12-02
Anlass: Welle 3 des Umsetzungsplans. Der PDF-Export erfüllte die Formvorgaben nicht (Zeilenabstand zu eng, kein Deckblatt, Inhaltsverzeichnis nicht auf eigenem Blatt, Teile nur von Hand zusammenfügbar). Der Satz läuft jetzt über Typst, Gestaltung nach dem eingereichten Projektantrag.
- `export.sh`: PDF über Pandoc → Typst (`assets/pandoc-fisi.typ`, `assets/fisi.typ`). LaTeX entfällt samt `PDF_ENGINE`, `TEXBIN`, `LINESTRETCH`, `DOCUMENTCLASS`. Neu: `TYPST`, `ZEILENVORSCHUB`, `TABELLENZEILE`, `FONTPATH`, `DECKBLATT`, `TOC`, `ANTRAG_PDF`, `NACHWEIS_PDF`, `KURZTITEL`, `FUSSTEXT`, `MMDC`. Ohne Typst Exit 2.
- Gestaltung: Carlito 11 pt (liegt mit OFL-Lizenz in `assets/fonts`), Zeilenvorschub 20,14 pt (am Testdokument 20,1 pt gemessen, wie im Antrag), schwarze Überschriften, Tabellen nur mit waagerechten Linien, Kopfzeile mit Kurztitel und Name, Fußzeile mit „Seite x von y“.
- Deckblatt als Seite 1 aus dem Front-Matter (sechs Angaben), Inhaltsverzeichnis auf eigener Seite, Kapitel 1 auf neuer Seite.
- Abgabe-PDF in einem Lauf: Antrag und Nachweisblatt als eingebundene PDF-Seiten; Kunden- und Administratordokumentation mit eigener Seitenzählung ab 1 und eigener Summe.
- Neu: `scripts/check_pdf.py` (Seiten je Teil, Format, Dateigröße, eingebettete Schriften, Wortbestand gegen die Quelle, Umfang des Textteils; Exit-Code-Vertrag wie die anderen Prüfskripte; Grenzwerte nur als Argument).
- Mermaid: Blöcke werden vorab mit `mmdc` gerendert und als Bild eingebunden (`assets/mermaid.lua`); ohne `mmdc` bleibt der Block als Code stehen und das Skript meldet es. `mermaid-filter` wird nicht mehr gebraucht. Mit echtem `mmdc` nicht ausgeführt (auf dem Entwicklungsrechner nicht installiert), nur mit einem Platzhalterprogramm getestet.
- Neu: `references/gestaltung.md` (jede Regel mit Umsetzung und Prüfung am PDF), `templates/deckblatt.md`. `export.md` und `/fisi-export` beschreiben den neuen Weg.
- DOCX bleibt ohne Gestaltung (nur mit `REFERENCE_DOCX`); eine eigene `reference.docx` gibt es nicht. Entscheidung offen.
- Das Paket wächst durch die Schrift auf 1,4 MB (Ziel aus dem Plan: unter 0,5 MB); Entscheidung offen, ob die Schrift im Paket bleibt.
- Noch nicht durch Evals belegt (S12 Export steht aus).

## 1.3.1 – 2026-12-02
Anlass: Welle 2 des Umsetzungsplans. Die Referenzen widersprachen sich an sieben Stellen und lagen hinter den Merkblättern zurück. VO § 20, MB 04-149, MB 04-111, MB 04-21 und MB 04-122 am 02.12.2026 neu abgerufen.
- `ihk-anforderungen.md`: Deckblatt nennt „Ausbildungsbetrieb und Praktikumsbetrieb“ (§8a ohne den NV-Vermerk dazu); Anlagen mit Verzeichnis, fortlaufender Nummer und Querverweis, Status V statt V (soll), weil das Merkblatt „darf maximal“ sagt; Inhalt des Textteils mit Meilensteinen; Verweise auch im Ausdruck nachvollziehbar; 10-Seiten-Regel der Kunden- und Administratordokumentation als V (soll); Präsentationsdauer aus der Verordnung als V (soll); „nicht erbracht“ (L-149) und „0 Punkte“ (L-111) je mit richtiger Fundstelle; die sechs Nachweisziele aus VO § 20 Abs. 2; L-KI mit richtigem Titel. Quellentabelle und offene Punkte liegen jetzt in `research/quellen.md`.
- `checklisten.md`: verrutschten Satz in die Einleitung gezogen; Inhaltsverzeichnis, Literatur, Glossar, Anlagenregeln, Seitenzählung, Inhalt des Textteils sowie Kunden- und Administratordokumentation als eigene Teile sind [V]; Präsentationsdauer [V (soll)].
- `dokumentarten.md` B.3: Reihenfolge wie in der Vorlage, Verweis auf `ihk-anforderungen.md` statt eigener Liste.
- `qualitaetspruefung.md`: Regel für den Projektantrag gestrichen (der Geltungsbereich schließt ihn aus); die Zulassungshürde verweist auf die Referenz.
- `antragspruefung-leipzig.md`: Der Schluss „nach dem dritten fehlerhaften Antrag wird nicht mehr abgelehnt“ ist entfernt (NV; belegt ist ein Nachbesserungsversuch). Ausgabeformat 1 bis 5 steht zusammen, „Profil“ dahinter.
- `modi.md`: Prüfmaßstab nennt Status P; `/fisi-redteam` hat einen Antragszweig ohne Schweregrade.
- `export.md`: sagt, was der Export nicht leistet (Zeilenabstand enger als anderthalbzeilig, kein Deckblatt, Inhaltsverzeichnis nicht auf eigenem Blatt, Reihenfolge der Teile). Am Skript ist nichts geändert; das folgt mit dem Typst-Export.
- Vorlage `ihk-projektdokumentation.md`: Deckblattfelder im Front-Matter, Abschnitt Meilensteine, Anlagenverzeichnis.
- Tests: Klasse `Referenzen` (8 Tests), darunter „IHK-Zahlen nur in `ihk-anforderungen.md`“ (Seiten, Dateigröße, Minuten, Fristen, Zulassungshürde; 40 h ausgenommen).
- Noch nicht durch Evals belegt (S3, S7, S8, S9 stehen aus).

## 1.3.0 – 2026-12-02
Anlass: Regeln aus acht Wissenschafts-Skills des Projektordners auf Deutsch und Ausbildungsniveau übertragen. Übernommen sind Vorgehen und Regeln in eigenen Worten, keine Texte.
- `schreibstil.md` neu: Arbeitsfolge Aussage → Beleg → Aufbau → Rhythmus → Wörter; Dichteregel (nur Projektstoff); Beobachtung und Deutung trennen; Zeitform; Stimme des Prüflings aus einer Stilprobe; Muster nach Gruppen, kein Wort ist verboten. Der Rat „lieber 12 dichte Seiten“ ist entfallen, maßgeblich ist der Umfang aus `ihk-anforderungen.md`.
- Neu: `diagramme.md` (Typwahl, druckfeste Mermaid-Muster für Netzplan, Zeitplan und Ablauf, Prüfliste Diagramm gegen Text), `zahlen-einheiten.md` (Angabe, Rundung, Plausibilität, GB/GiB, Bit/Byte), `praesentation.md` (Aufbau, Folienregeln, Proben, Sichtprüfung).
- `quellen.md`: vier Prüfschritte, sieben Status je Quelle, Zitiermuster mit Echtheitsmerkmal je Quellentyp, Ausgabeformat für `/fisi-sources`.
- `qualitaetspruefung.md`: erst die tragenden Aussagen kartieren; jeder Befund mit Fundstelle, Beobachtung, Maßstab, Bedeutung, Empfehlung; „im Dokument nicht enthalten“ statt „nicht gemacht“.
- `check_doc.py`: neue Liste „Absätze ohne prüfbaren Beleg“ (ab 40 Wörtern ohne Zahl, Verweis, Befehl oder Platzhalter; Hinweis, kein Befund). Rubrik „Floskeln/KI-Muster“ heißt „Floskeln“.
- Vorlagen: Projektakte mit Abschnitt „Stilprobe“; Netzplan in Graustufen mit `accTitle`; Präsentation endet auf einer Fazitfolie, dahinter Reservefolien.
- Herkunft: `unslop-academic-writing`, `scientific-writing`, `peer-review`, `scientific-critical-thinking`, `citation-verification`, `uncertainty-and-units`, `scientific-slides` (laut Frontmatter MIT) und `markdown-mermaid-writing` (Apache-2.0, Stilregeln von Superior Byte Works) aus `KalarisLabs/research-agent-skills`. Nicht übernommen: Statistik, Reporting-Richtlinien, DOI-Abfragen, Zeitschriften-Zitierstile, englische Wortlisten, Messunsicherheit nach GUM, Konferenzformate.
- Noch nicht durch Evals belegt.

## 1.2.3 – 2026-12-02
Anlass: Redteam vom 02.12.2026 (`../REDTEAM-BEFUNDE.md`, Skriptbefunde). Nur Skripte und Tests.
- `check_doc.py`, Geheimnisse: findet jetzt Variablennamen (`MYSQL_ROOT_PASSWORD: …`, `API_KEY_PROD = …`), ausgezeichnete Beschriftungen (`**Passwort:** …`), Zugangsdaten in URLs und Werte in einer Tabellenspalte „Passwort“. Kein Fund mehr bei „Passwort: siehe Passwortmanager“, „Token: keiner“ und ähnlichen Verweisen.
- `check_doc.py`, Summen: erkennt „Gesamtkosten“, „Total“, „Insgesamt“, „Σ“, rechnet Zellen mit Einheit oder „ca.“ („2 Std.“, „ca. 2 h“), prüft Zwischensummen gegen ihren Abschnitt und die Endsumme gegen alle Wertzeilen (vorher wurde nur die erste Summenzeile geprüft).
- Leere Dateien enden bei beiden Prüfskripten mit Exit 2 („nichts geprüft“).
- `check_antrag.py`: Gesamtzeile ohne Einheit („Gesamt: 45“) und in den Schreibweisen „Total“, „Insgesamt“, „∑“, „Gesamtaufwand“; „Gesamttest und Abnahme“ ist eine Phase. Zeitpläne als reine Aufzählung oder mit Phasen als Überschriften werden richtig gelesen, tiefer eingerückte Unterpunkte zählen nicht doppelt. Phasenzeilen mit Klammerzusatz zählen; HTML-Kommentare werden ignoriert; ein Feld nur mit Kommentar oder Trennlinie gilt als leer. Tabellen: Summenzeile in beliebiger Spalte, Stundenspalte auch als „Dauer (h)“, eine Spalte „Stundensatz“ wird nicht mehr als Stundenspalte gewählt.
- `wirtschaftlichkeit.py`: CSV in Windows-Kodierung wird gelesen (mit Hinweis), `nan`/`inf` sind Eingabefehler, Gleichstand in der Nutzwertanalyse wird benannt.
- `export.sh`, `dist.sh`: Schalter gelten nur bei 1/true/yes/ja/on (`FORCE=0` ist aus); Quelle kann nie Ziel sein; relatives Ziel bei `dist.sh` gilt ab dem Aufrufverzeichnis.
- Tests: 66 (Klasse `RedteamSkripte`, 17 Tests, jeder mit Gegenfall; darunter erstmals `dist.sh` und der Exit-2-Pfad über die Kommandozeile).
- Bekannt und offen: Versionsnummern wie 2.4.1.0 werden als öffentliche IP gemeldet; öffentliche IPv6-Adressen nicht erkannt; Stundenbereiche („2–3“) werden nicht als Bereich behandelt.

## 1.2.2 – 2026-12-02
Anlass: Redteam vom 02.12.2026 (`../REDTEAM-BEFUNDE.md`, R1 bis R6). Nur Regeltexte.
- KI-Kennzeichnung: Der Skill schreibt sie nicht mehr ungefragt in den Text. Er protokolliert seinen Einsatz in der Projektakte (neuer Abschnitt „KI-Einsatz“) und fragt einmal, bei Review, IHK-Prüfung oder vor dem Export. Neu: Prüfpunkt „KI-Kennzeichnung“ in `qualitaetspruefung.md`, Zeile in der Doku-Checkliste; fehlt die Kennzeichnung bei bekanntem Einsatz in einer Abgabefassung, ist das KRITISCH (IHK zu Leipzig, L-KI).
- Faktenbasis: Ergebnisse, Messwerte und Zeiten aus einer bloßen Aussage (ANGABE) stehen im Text immer mit `[[NACHWEIS: …]]` und in der Liste „Offene Nachweise“. BELEGT setzt nur der Prüfling.
- Übungsarbeiten: angenommene Werte nur mit dauerhafter Kennzeichnung im Kopf, in der Fußzeile jeder Seite und an der Zahl selbst; die Kennzeichnung wird nicht entfernt.
- Neu geregelt: kein nachträgliches Rekonstruieren von Projekttagebuch und Zeitnachweis; Beispielwerte aus `examples/` wandern nicht in echte Arbeiten. Korrigiert: Eine Rechtschreibkorrektur ändert den Text und zählt als KI-Einsatz.

## 1.2.1 – 2026-12-02
Anlass: Audit vom 02.12.2026 (`../SKILL-AUDIT.md`), Wellen 0 und 1 des Umsetzungsplans. Nur Skripte und Paketbau; Regeltexte unverändert.
- `export.sh`: keine doppelten Kapitelnummern mehr („1 1 Einleitung“) – Pandoc nummeriert nur noch mit `NUMBER_SECTIONS=1`. Mermaid-Zweig repariert (die Bedingung rief die nicht vorhandene Option `pandoc --list-filters` auf und war immer falsch). Vorhandene Ausgabedatei wird nicht mehr überschrieben (Exit 2, `FORCE=1` ersetzt). Neu: `TEXBIN`.
- `check_antrag.py`: keine Fehlalarme mehr an der eigenen Vorlage (verneinte Präsentationsmittel wie „kein Smartphone, kein WLAN“; Pfeil und Fragezeichen sind keine Zweifel; ein Kapitel mit Unterkapiteln ist nicht leer). Präsentationsmittel werden nur im gleichnamigen Abschnitt gesucht. Zeitplantabellen mit Phasenzeile und Unterzeilen werden nicht mehr doppelt gezählt; weicht die Zwischensumme ab, gibt es einen eigenen Befund. „intern/extern“ trifft nicht mehr auf „Internet“.
- `check_antrag.py` bei PDF/DOCX: ohne erkennbare Gesamtzeile Exit 2 statt einer Zufallssumme (vorher 15 h statt 40 h, „keine Befunde“). Bei PDF sind Summenvergleiche Hinweise der Stufe E; Gesamtzeile und Rahmen werden weiter verbindlich geprüft.
- `wirtschaftlichkeit.py`: `1.890` ist 1.890 € (vorher 1,89 €); Gewichte mit Prozentzeichen; fehlende Zelle, fehlende Datei und unlesbare Zahl enden mit Meldung und Exit 2 statt Traceback; `nwa --skala` mit Warnung bei Punkten außerhalb der Skala.
- `check_doc.py`: Geheimnisprüfung bewertet den Wert statt der Zeile (ein `<` in der Zeile verdeckte vorher ein Kennwort); `--min-pages`; „Hilfsmittel“, „Kundendokumentation“, „Administratordokumentation“ gelten als zulässig unnummeriert.
- Neu: `scripts/dist.sh` baut das Upload-Paket ohne Laufarchiv, Caches und Git-Daten. `AGENTS.md` ist die einzige Pflegeanleitung, `CLAUDE.md` verweist darauf. Probelauf `bfwtest/` und Altlasten liegen nicht mehr im Skill-Ordner.
- Nach dem Redteam vom selben Tag drei Rückschritte dieser Version behoben: `Passwort: $Sommer2026!` gilt wieder als Fund (nur `$VARIABLE`, `${…}`, `$(…)`, `{{ … }}` sind Verweise); Zeitplantabellen, deren Phasenzeile schon die erste Aufgabe nennt, werden wieder richtig summiert; die Verneinung bei Präsentationsmitteln gilt nur noch für das Gerät, auf das sie sich bezieht („ohne Beamer und mit Smartphone“ ist ein Befund, „kein Smartphone, Handy oder Tablet“ keiner). „Internetzugang“ wird jetzt wie „Internet“ behandelt.
- Tests: 49 statt 30 (Klasse `AuditBefunde`), jeder vor der Korrektur rot; drei davon prüfen Gegenfälle in beide Richtungen.

## 1.2.0 – 2026-11-12
- Prüfskripte: gemeinsamer Lader `scripts/_textload.py`; `check_antrag.py` und `check_doc.py` lesen jetzt `.md`, `.txt`, `.docx`, `.odt`, `.rtf`, `.html` und `.pdf` (mit Textebene). Klare Fehler mit Exit 2 (Datei fehlt, kein UTF-8, Format nicht unterstützt, Konverter fehlt, PDF ohne Textebene, beschädigte Datei), Konvertierungswarnung bei DOCX/PDF.
- Exit-Code-Vertrag dokumentiert und je Befundkategorie getestet (rechnen, rahmen, inhalt, praesentation, text, leeres_feld, Stufe E). Exit 0 heißt nie „bestanden“; `check_antrag.py --strict`; Befunde tragen `kategorie`; JSON enthält `exit_code`, `profil`, `quelle`.
- Profil begrenzt: `SKILL.md` „Geltungsbereich“, `ihk-anforderungen.md` und `antragspruefung-leipzig.md` stellen klar, dass 40 h und Leipziger Maßstäbe nur für FISI/IHK Leipzig gelten und „unter 40 h“ kein Fehler ist.
- `antragspruefung-leipzig.md`: Entscheidungshilfe P-A/P-H (Gegenstand, Gliederung, Gesamtaufwand), Tabelle zulässiger/unzulässiger Baustein-Schärfe.
- `integritaet.md`: Kennzeichnungsvorlage mit Platzhaltern für Werkzeug, Modell, Datum, Einsatzstelle und Art der Unterstützung statt fest eingetragenem Werkzeug.
- `SKILL.md` entschlackt: kürzere Beschreibung, sechs statt zehn Workflow-Schritte, Tabelle „Skripte – wann welches“. `/fisi-review` lädt `techcheck.md` für die Fachlichkeit (PEAP-/MSCHAPv2-Befund aus S4).
- Tests: 30 Skript-Tests (Formate, Exit-Codes, gute Anträge dürfen nichts Schwerwiegendes auslösen); Evals 10–12 (`/fisi-sources`, `/fisi-write`, `/fisi-export`), Trigger-Set, Baseline ohne Skill; S6-Kriterium neu formuliert. Siehe `tests/TESTBERICHT.md` Abschnitt 7.

## 1.1.0 – 2026-11-12
Anlass: Prüfer-Checkliste mit Textbausteinen der IHK zu Leipzig (Version 2.0) und zwei Beispielanträge.
- Neu: `references/antragspruefung-leipzig.md` – Beanstandungskatalog je Antragsfeld mit Stufen P-A (Ablehnung) und P-H (Hinweis), Entscheidungslogik, Antwort zur Pufferfrage, verallgemeinerte Lehren aus den Beispielanträgen, Ausgabeformat für `/fisi-ihk` beim Antrag.
- Neu: Status **P** (Prüferpraxis Leipzig) in `ihk-anforderungen.md`; Quelle L-CL, Rohtext in `research/L-CL-checkliste-textbausteine-v2.0.md`.
- Geändert: Dokumentationsanteil – die Begrenzung auf 20 % entfällt laut Prüfungsausschuss (04.10.2021, L-CL); nur der DIHK-Richtwert bleibt als E. Vorher NV.
- Neu in `ihk-anforderungen.md`: Gesamtaufwand über Rahmen = Ablehnung (P-A), Summenfehler = Hinweis, mobile Geräte und Internet/WLAN in der Prüfung, erschlossene Feldliste (NV), Genehmigung mit Auflage nach wiederholt fehlerhaftem Antrag (Zählweise NV).
- Neu: `scripts/check_antrag.py` – Teilaufgaben-, Phasen- und Gesamtsummen, Rahmen, Puffer, mehrere Gesamtsummen („ODER“), leere Felder, Themenabdeckung (Abgrenzung, Schnittstellen, Alternativen, Wirtschaftlichkeit, Testdoku, Admin-/Kundendoku, intern/extern, Mengengerüst), Präsentationsmittel, doppelte Wörter, Zweifel im Text.
- Überarbeitet: `templates/ihk-projektantrag.md` (Leipziger Feldreihenfolge, Abgrenzung, Schnittstellen, Alternativen, Wirtschaftlichkeit, Puffer, Anlagen), Antrags-Checkliste in `checklisten.md` mit P-Stufen, Modi `/fisi-ihk` und `/fisi-plan`, `dokumentarten.md` B.2.
- Ergänzt aus dem Merkblatt-Ausdruck MB 04-111 (`research/L-111-merkblatt-ausdruck.pdf`): Punkteverteilung je Unterkriterium (Doku 60, Präsentation 30) in `ihk-anforderungen.md` §7; Projektbegriff (abgegrenzter Teilauftrag, kundenspezifische Wünsche, wirtschaftliche Gesichtspunkte); Zielgruppe/Rolle des Ausschusses vor der Präsentation angeben; keine erneute Verlaufsbeschreibung; Inhalt des Fachgesprächs; Zeitnachweis mit der Doku. Folgeänderungen in `checklisten.md`, `templates/praesentation.md`, `fachgespraech.md`; neue Abschnitte „Bezug zum Bewertungsraster“ (`antragspruefung-leipzig.md`) und „Gewichtung nach Leipziger Raster“ (`qualitaetspruefung.md`).
- Antragsformat verbindlich: Beim Antrag gilt nur das Format aus `antragspruefung-leipzig.md` (Stufen P-A, P-H, E); keine 12-Kriterien-Rubrik, keine Prozent-Gesamtorientierung, keine Schweregrade. Textbausteine übernehmen die Stufe aus L-CL ohne Verschärfung; was nicht im Katalog steht, ist E ohne Baustein. `check_antrag.py`: leeres Feld und mehrere Gesamtsummen jetzt E. `checklisten.md`: „Zweifel/ODER“ von P-H auf E korrigiert (Widerspruch aus Testlauf S8).
- Neu: `examples/beispiel-4-projektantrag-logging.md` (fiktiver Antrag), Testfixture `tests/fixtures/antrag-listenformat-fehler.md`, Evals 8 und 9, fünf Tests für `check_antrag.py`.

## 1.0.1 – 2026-10-29

- `export.sh` (PDF): Standardklasse `scrartcl` statt `scrreprt` (kein Seitenumbruch je Hauptkapitel), `LINESTRETCH` 1.2 statt 1.5 (entspricht etwa Word „1,5-zeilig“), Bildhöhe über `MAXIMGHEIGHT` (Standard 0.45) begrenzt – für Pandoc ≥ 3 (`\pandocbounded`) und 2.x (`\maxheight`). Neu überschreibbar: `DOCUMENTCLASS`, `MAXIMGHEIGHT`. Anlass: Seitenzahlen lagen gegenüber den IHK-Umfangsgrenzen etwa doppelt so hoch, hohe Diagramme lösten „Float too large“ aus.
- `references/export.md` an die neuen Standards angepasst.

## 1.0.0 – 2026-10-23

- Erste Version: SKILL.md, 12 Referenzen, 18 Vorlagen, 3 fiktive Lernbeispiele, 3 Skripte, 9 Modus-Commands.
- IHK-Leipzig-Recherche (Stand 23.10.2026): L-149 (08/2026), L-111, L-KI (03/2026), L-TK, L-NW, FIAusbV §§ 19–25.
- Skill von `fisi-facharbeit` in `abschlussarbeit` umbenannt.
