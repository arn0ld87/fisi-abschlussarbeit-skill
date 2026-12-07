#!/usr/bin/env python3
"""Mechanische Prüfung eines IHK-Projektantrags (Markdown, Text, DOCX, ODT, PDF mit Textebene).

Prüft: Stundensummen (Teilaufgaben -> Phase -> Gesamt), Überschreitung des Rahmens,
mehrere Gesamtsummen ("ODER"), Pufferzeile, leere Felder, Stichwort-Abdeckung der Punkte,
die Prüfer in Leipzig häufig beanstanden (references/antragspruefung-leipzig.md),
Präsentationsmittel (Smartphone, WLAN), doppelte Wörter, Zweifel im Antragstext.

Profil: Standard ist FISI, IHK zu Leipzig, Rahmen "höchstens 40 Stunden" inklusive
Dokumentation (FIAusbV § 20). Für andere Berufe oder Kammern --max-stunden setzen und die
Regeln prüfen; die Stichwort- und Präsentationsregeln sind Leipziger Prüferpraxis.
Weniger als der Rahmen ist kein Fehler.

Eingabeformate: .md/.txt direkt; .docx/.odt/.rtf/.html über Pandoc; .pdf über pdftotext
(nur mit Textebene). Bei konvertierten Formaten steht eine Warnung in der Ausgabe:
Tabellen und Layout können verloren gehen.

Erkannte Stundenformate: "(2 h)", "– 12 Stunden", "5 Std.", "7,5 h" und Markdown-Tabellen
mit Stundenspalte (Teilaufgaben dort als Unterzeilen oder als "(2 h)" in der Tätigkeitszelle). Teilaufgaben sind Aufzählungszeilen, Phasen alle anderen Zeilen mit
Stunden, Gesamtzeilen beginnen mit "Gesamt", "Summe" oder "Zeitplanung:".

EXIT-CODE-VERTRAG (die Stichwortprüfung ist eine Heuristik):
  0  Kein Rechen- und kein Rahmenbefund der Stufen P-A/P-H. Das heißt NICHT "Antrag bestanden"
     oder "genehmigungsfähig": Inhalts-, Präsentations- und Textbefunde stehen trotzdem im
     Bericht und ändern den Exit-Code nur mit --strict.
  1  Mindestens ein Rechen- oder Rahmenbefund der Stufe P-A/P-H (Summenfehler, Rahmen
     überschritten, keine Stunden erkannt). Bei PDF-Eingabe sind Summenvergleiche nur
     Hinweise der Stufe E (Tabellen kommen als Fließtext an); die Rahmenprüfung gilt. Mit --strict zusätzlich bei jedem Befund der
     Stufen P-A, P-H oder V (Inhalt, Präsentationsmittel, Textfehler, Pflichtangaben).
     Befunde der Stufe E lösen nie Exit 1 aus.
  2  Eingabe- oder Umgebungsfehler: Datei fehlt, nicht lesbar, nicht unterstützt, Konverter
     fehlt, PDF ohne Textebene, oder im extrahierten Text (PDF/DOCX) keine Gesamtzeile
     erkennbar. Es wurde nichts geprüft.

Aufruf:
  python3 check_antrag.py antrag.md [--max-stunden 40] [--strict] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _textload import LoadError, load  # noqa: E402

PROFIL = "FISI, IHK zu Leipzig (FIAusbV 2020, Rahmen höchstens {h} h inkl. Dokumentation)"
HOURS_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:h\b|std\b\.?|stunden?\b)", re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*(?:[-*•–]\s+|\d+\)\s+)")
# Gesamtzeile: „Gesamt: 40 Stunden“, „Summe“, „Total“, „Insgesamt“, „∑ 40 h“, „Gesamtaufwand …“.
# „Gesamttest und Abnahme – 4 Stunden“ ist eine Phase, deshalb nur bekannte Zusammensetzungen.
_TOTAL_WORT = r"(?:gesamt(?:summe|aufwand|stunden|zeit|dauer)?|summe|total|insgesamt)"
TOTAL_RE = re.compile(r"^\W*(?:[∑Σ]|" + _TOTAL_WORT + r"\b|zeitplanung\s*:)", re.IGNORECASE)
# Gesamtzeile ohne Einheit („Gesamt: 45“): nur wenn die Zeile aus Beschriftung und Zahl besteht.
TOTAL_OHNE_EINHEIT_RE = re.compile(r"^\W*(?:[∑Σ]|" + _TOTAL_WORT + r")\W*(\d+(?:[.,]\d+)?)\W*$", re.IGNORECASE)
SUMCELL_RE = re.compile(r"^\W*(?:[∑Σ]|" + _TOTAL_WORT + r")(?=\W|$)", re.IGNORECASE)
STUNDENSPALTE_RE = re.compile(r"stunden|std|aufwand|dauer|zeit(?!raum|punkt|plan)|^h$|\(h\)", re.IGNORECASE)
KEINE_STUNDENSPALTE_RE = re.compile(r"satz|kosten|preis|€|\beur\b", re.IGNORECASE)
# Teilaufgabe mit Stunden in Klammern innerhalb einer Tabellenzelle: „Ist-Prozess aufnehmen (2 h)“.
# Nur Klammerangaben, damit „Wiederherstellung in unter 2 Stunden“ nicht als Teilaufgabe zählt.
ZELLEN_TEILAUFGABE_RE = re.compile(r"\((\d+(?:[.,]\d+)?)\s*(?:h|std\.?|stunden?)\)", re.IGNORECASE)
LEERZEILE_RE = re.compile(r"\s*(?:([-*_])\s*){3,}")  # Trennlinie zählt nicht als Inhalt
PUFFER_RE = re.compile(r"puffer|reserve", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"\[\[(OFFEN|NACHWEIS|QUELLE|PRÜFEN|PRUEFEN)\s*:?\s*([^\]]*)\]\]")
DOUBLE_WORD_RE = re.compile(r"\b([A-Za-zÄÖÜäöüß]{3,})\s+\1\b", re.IGNORECASE)
# Pfeile („Ausgangswert → Zielwert“) und Fragezeichen sind keine Zweifel und stehen auch in der Vorlage.
DOUBT_RE = re.compile(r"ich weiß nicht|weiß ich nicht|unsicher,? ob|\bODER\b")
NEG_RE = re.compile(r"\b(kein(e[nmrs]?)?|ohne|nicht|weder)\b", re.IGNORECASE)
MOBIL_RE = re.compile(r"smartphone|handy|tablet|ipad|iphone", re.IGNORECASE)
NETZ_RE = re.compile(r"\b(wlan|wifi|internet|online|cloud)", re.IGNORECASE)

# Befundkategorien (Feld "kategorie") und ihr Verhalten beim Exit-Code
KAT_CALC = {"rechnen", "rahmen"}  # Exit 1 bei P-A/P-H
# alle anderen Kategorien: inhalt, praesentation, text, leeres_feld -> nur mit --strict

# (Schlüssel, Beschriftung, Muster, Stufe laut antragspruefung-leipzig.md)
TOPICS = [
    ("abgrenzung", "Abgrenzung / nicht Bestandteil", r"abgrenz|nicht bestandteil|nicht teil|außerhalb des projekts", "P-H"),
    ("schnittstellen", "Projektschnittstellen", r"schnittstelle", "P-H"),
    ("alternativen", "Alternativen / Variantenvergleich", r"alternativ|variante|gegenüberstell|nutzwert|vergleich", "P-H"),
    ("wirtschaftlichkeit", "Wirtschaftlichkeitsbetrachtung", r"wirtschaftlich|amortisation|kosten-nutzen|kostenvergleich", "P-H"),
    ("testdoku", "Testdokumentation / Testprotokoll", r"testprotokoll|testdokumentation|testfälle|testplan", "P-H"),
    ("kundendoku", "Admin-/Benutzer-/Kundendokumentation", r"runbook|anwenderanleitung|benutzerdokumentation|administratordokumentation|admindoku|betriebshandbuch|kundendokumentation|endbenutzer", "P-H"),
    ("intern_extern", "Intern/extern bzw. Auftraggeber", r"\bintern(e[rsnm]?)?\b|\bextern(e[rsnm]?)?\b|auftraggeber|\bkunde", "P-H"),
    ("mengengeruest", "Mengengerüst (Zahl der Nutzer/Geräte/Server …)",
     r"\b\d+\s*(nutzer|benutzer|clients?|server|vms?|standorte?|mitarbeiter|geräte|endpunkte|knoten|arbeitsplätze|accounts?)", "P-H"),
    ("praesentationsmittel", "Präsentationsmittel angegeben", r"präsentationsmittel", "V"),
]


def to_float(s: str) -> float:
    return float(s.replace(",", "."))


def fmt(x: float) -> str:
    return str(int(x)) if x == int(x) else f"{x:g}"


COMMENT_START_RE = re.compile(r"^\W*(?:→|>|hinweis\b|anmerkung\b|anm\.|notiz\b)", re.IGNORECASE)


def is_prose(text: str, m: re.Match) -> bool:
    """True, wenn eine Zeile mit Stundenangabe Fließtext ist und keine Phase.

    Sonst würden Zweifels- und Kommentarsätze („Ich weiß nicht, ob man … 35 Stunden
    schreibt“) als eigene Phase mitgezählt und die Summen verfälscht (Doppelzählung).
    Fließtext ist: Zeile beginnt mit Pfeil/Hinweis-Marker, beginnt klein (Fortsetzung
    eines umbrochenen Satzes) oder der Text läuft nach der Stundenangabe mit mindestens
    zwei weiteren Wörtern weiter. Phasenzeilen enden dagegen auf die Stundenangabe
    („– 12 Stunden“, „(5 h)“) oder haben höchstens ein Wort dahinter.
    """
    if COMMENT_START_RE.match(text):
        return True
    first = re.search(r"[^\W\d_]", text)
    if first and first.group(0).islower():
        return True
    rest = text[m.end():]
    if re.fullmatch(r"\W*[(\[].*[)\]]\W*", rest):
        return False  # „Analyse – 8 Stunden (Ist-Analyse, Soll-Konzept)“ ist eine Phase mit Zusatz
    return len(re.findall(r"[^\W\d_]+", rest)) >= 2


def parse_hours(lines: list[str]) -> dict:
    """Sammelt Phasen, Teilaufgaben und Gesamtzeilen aus Listen-/Fließtextformat.

    Aufzählungen: Steht die Aufzählung unter einer Phasenzeile („Analyse – 8 Stunden“), sind die
    Punkte ihre Teilaufgaben. Besteht der Zeitplan nur aus einer Aufzählung („- Analyse (8 h)“,
    „- Planung (10 h)“) oder stehen die Punkte unter Überschriften ohne Stunden, ist jeder Punkt
    eine eigene Phase. Tiefer eingerückte Unterpunkte erläutern ihre Teilaufgabe und zählen nicht mit.
    """
    phases: list[dict] = []
    totals: list[dict] = []
    neu_beginnen = True  # nach einer Überschrift ohne Stunden gehört ein Punkt nicht zur vorigen Phase

    def phase(no, hours, text, bullet, indent):
        phases.append({"line": no, "hours": hours, "text": text, "children": [],
                       "bullet": bullet, "indent": indent, "child_indent": None})

    for no, line in enumerate(lines, 1):
        if line.lstrip().startswith("|"):
            continue  # Tabellen separat
        if re.match(r"^#\s", line):
            continue  # Dokumenttitel (Überschrift Ebene 1) ist keine Phase
        text = line.strip()
        m = HOURS_RE.search(line)
        if TOTAL_RE.match(text):
            if m:
                totals.append({"line": no, "hours": to_float(m.group(1)), "text": text})
            elif (ohne := TOTAL_OHNE_EINHEIT_RE.match(text)):
                totals.append({"line": no, "hours": to_float(ohne.group(1)), "text": text})
            continue
        if not m:
            if re.match(r"^#{2,6}\s", line):
                neu_beginnen = True
            continue
        hours = to_float(m.group(1))
        if BULLET_RE.match(line):
            indent = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
            ph = phases[-1] if phases and not neu_beginnen else None
            if ph is None or (ph["bullet"] and indent <= ph["indent"]):
                # Ein Punkt wird nur dann zur Phase, wenn er wie eine Phasenzeile aussieht.
                # „- Wiederherstellung in unter 2 Stunden, nachgewiesen …“ ist ein Ziel, kein Zeitplan.
                if not ((text.endswith(".") and len(text) > 60) or is_prose(text, m)):
                    phase(no, hours, text, True, indent)
                    neu_beginnen = False
            else:
                if ph["child_indent"] is None:
                    ph["child_indent"] = indent
                if indent <= ph["child_indent"]:
                    ph["children"].append({"line": no, "hours": hours, "text": text})
        elif (text.endswith(".") and len(text) > 60) or is_prose(text, m):
            continue  # Fließtext mit Stundenangabe, keine Phase
        else:
            phase(no, hours, text, False, -1)
            neu_beginnen = False
    return {"phases": phases, "totals": totals}


def empty_sections(lines: list[str]) -> list[tuple[int, str]]:
    """Überschriften ohne Inhalt bis zur nächsten Überschrift gleicher oder höherer Ebene.

    Ein Kapitel, das nur aus Unterkapiteln besteht, ist nicht leer.
    """
    heads = [(i, len(m.group(1))) for i, l in enumerate(lines) if (m := re.match(r"^(#{1,4})\s+\S", l))]
    out = []
    for n, (i, lvl) in enumerate(heads):
        end = next((j for j, l2 in heads[n + 1:] if l2 <= lvl), len(lines))
        if not any(l.strip() and not LEERZEILE_RE.fullmatch(l) for l in lines[i + 1:end]):
            out.append((i + 1, lines[i].lstrip("# ").strip()))
    return out


def praesentation_abschnitt(text: str) -> str:
    """Text des Felds „Präsentationsmittel“ bis zur nächsten Überschrift (sonst bis zum Ende)."""
    m = re.search(r"^#{1,6}[^\n]*präsentationsmittel[^\n]*\n(.*?)(?=^#{1,6}\s|\Z)", text, re.I | re.S | re.M)
    if m:
        return m.group(1)
    m = re.search(r"präsentationsmittel(.*)", text, re.I | re.S)
    return m.group(1) if m else ""


BRECHER_RE = re.compile(r"^(mit|aber|sondern|jedoch|dafür|stattdessen|nur)$", re.IGNORECASE)
BINDER_RE = re.compile(r"^(und|oder|noch|sowie|bzw)$", re.IGNORECASE)
NACH_NEG_RE = re.compile(r"^(nicht|kein(e[nmrs]?)?|verboten|untersagt|ausgeschlossen)$", re.IGNORECASE)


def _woerter(s: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", s)


def _ist_geraet(wort: str) -> bool:
    return bool(MOBIL_RE.search(wort) or NETZ_RE.search(wort))


def _verneint(satz: str, m: re.Match) -> bool:
    """Gilt die Verneinung im Satz für genau diesen Treffer?

    Vorangestellt („kein Smartphone“, „weder … noch Tablet“, „kein Smartphone, Handy oder
    Tablet“): Zwischen Verneinung und Treffer dürfen höchstens vier Wörter stehen, kein
    Wort wie „mit“/„aber“ („ohne Beamer und mit Smartphone“ ist nicht verneint), und über
    ein Komma hinweg nur weitere Geräte und Bindewörter („Kein Beamer nötig, Smartphone …“
    ist nicht verneint).
    Nachgestellt („Smartphone nutzen wir nicht“, „Smartphone: nicht erlaubt“): die
    Verneinung folgt nach höchstens zwei Wörtern, ohne Komma dazwischen.
    """
    davor = satz[:m.start()]
    negs = list(NEG_RE.finditer(davor))
    if negs:
        luecke = davor[negs[-1].end():]
        woerter = _woerter(luecke)
        frei = not any(BRECHER_RE.match(w) for w in woerter) and len(woerter) <= 4
        if frei and ("," not in luecke or all(_ist_geraet(w) or BINDER_RE.match(w) for w in woerter)):
            return True
    danach = satz[m.end():].split(",")[0]
    woerter = _woerter(danach)
    for i, w in enumerate(woerter[:4]):
        if NACH_NEG_RE.match(w):
            return i <= 3 and not any(_ist_geraet(x) for x in woerter[1:i])
    return False


def unverneint(abschnitt: str, muster: re.Pattern) -> bool:
    """True, wenn das Muster mindestens einmal ohne zugehörige Verneinung vorkommt."""
    for satz in re.split(r"[.;\n]", abschnitt):
        for m in muster.finditer(satz):
            if not _verneint(satz, m):
                return True
    return False


def parse_tables(lines: list[str]) -> list[dict]:
    """Findet Tabellen mit Stundenspalte und Summenzeile.

    Liefert je Tabelle auch die Phasen (eine je Gruppe) mit Stunden und, falls vorhanden, der
    Summe der Teilaufgaben: aus Unterzeilen oder aus Klammerangaben in den Textzellen der
    Phasenzeile („| Analyse | Ist-Aufnahme (2 h), Anforderungen (1 h) | 3 h |“).
    """
    out = []
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            header = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            col = next((k for k, c in enumerate(header)
                        if STUNDENSPALTE_RE.search(c) and not KEINE_STUNDENSPALTE_RE.search(c)), None)
            j = i + 2
            rows = []
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                rows.append((j + 1, [c.strip() for c in lines[j].strip().strip("|").split("|")]))
                j += 1
            if col is not None:
                # Gruppen bilden: Zeile mit Beschriftung in Spalte 1, darunter Unterzeilen ohne Beschriftung.
                # Zwei übliche Schreibweisen:
                #   a) Phasenzeile nur mit Zahl („| **Analyse** | | **8** |“): die Zahl ist eine
                #      Zwischensumme der Unterzeilen und zählt nicht doppelt.
                #   b) Phasenzeile nennt schon die erste Aufgabe („| Analyse | Ist-Aufnahme | 5 |“):
                #      die Zahl gehört zu dieser Aufgabe und zählt mit.
                groups, total = [], None
                for no, cells in rows:
                    if col >= len(cells):
                        continue
                    label = re.sub(r"[*_]", "", cells[0]).strip()
                    num = re.search(r"(\d+(?:[.,]\d+)?)", cells[col].replace("*", ""))
                    hours = to_float(num.group(1)) if num else None
                    if any(SUMCELL_RE.match(re.sub(r"[*_`]", "", c)) for k, c in enumerate(cells) if k != col):
                        if hours is not None:
                            total = {"line": no, "hours": hours}
                    elif label or not groups:
                        eigene_aufgabe = any(c.strip(" *_") for k, c in enumerate(cells) if k not in (0, col))
                        zellen = [to_float(m.group(1)) for k, c in enumerate(cells) if k not in (0, col)
                                  for m in ZELLEN_TEILAUFGABE_RE.finditer(c)]
                        groups.append({"line": no, "label": label, "hours": hours, "children": [],
                                       "eigene_aufgabe": eigene_aufgabe, "zellen": zellen})
                    elif hours is not None:
                        groups[-1]["children"].append(hours)
                body, subtotals, phases = [], [], []
                for g in groups:
                    teil = None
                    if g["children"] and g["eigene_aufgabe"]:
                        h = sum(g["children"]) + (g["hours"] or 0)
                    elif g["children"]:
                        h = teil = sum(g["children"])
                        if g["hours"] is not None and abs(g["hours"] - teil) > 1e-9:
                            subtotals.append({"line": g["line"], "label": g["label"], "hours": g["hours"],
                                              "sum": teil, "art": "Unterzeilen"})
                            h = g["hours"]
                    elif g["hours"] is not None:
                        h = g["hours"]
                        if g["zellen"]:
                            teil = sum(g["zellen"])
                            if abs(h - teil) > 1e-9:
                                subtotals.append({"line": g["line"], "label": g["label"], "hours": h,
                                                  "sum": teil, "art": "Teilaufgaben"})
                    else:
                        continue
                    body.append(teil if g["children"] and not g["eigene_aufgabe"] else h)
                    phases.append({"line": g["line"], "text": g["label"], "hours": h, "teil": teil})
                if body:
                    out.append({"start": i + 1, "sum": sum(body), "total": total, "subtotals": subtotals,
                                "phases": phases})
            i = j
        else:
            i += 1
    return out


def analyse(text: str, max_h: float) -> dict:
    # HTML-Kommentare sind kein Antragstext; Zeilenumbrüche bleiben, damit Zeilennummern stimmen.
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    lines = text.splitlines()
    parsed = parse_hours(lines)
    phases, totals = parsed["phases"], parsed["totals"]
    findings: list[dict] = []

    def add(stufe: str, kat: str, stelle: str, befund: str) -> None:
        findings.append({"stufe": stufe, "kategorie": kat, "stelle": stelle, "befund": befund})

    # Teilaufgaben gegen Phase
    for ph in phases:
        if ph["children"]:
            s = sum(c["hours"] for c in ph["children"])
            if abs(s - ph["hours"]) > 1e-9:
                add("P-H", "rechnen", f"Zeile {ph['line']}",
                    f"Phase „{ph['text']}“ nennt {fmt(ph['hours'])} h, die Teilaufgaben ergeben {fmt(s)} h.")

    # Phasen gegen Gesamt
    puffer = [p for p in phases if PUFFER_RE.search(p["text"])]
    core = [p for p in phases if p not in puffer]
    sum_core = sum(p["hours"] for p in core)
    sum_all = sum(p["hours"] for p in phases)
    for t in totals:
        if abs(t["hours"] - sum_all) > 1e-9 and abs(t["hours"] - sum_core) > 1e-9:
            erwartet = f"{fmt(sum_core)} h" + (f" (mit Puffer {fmt(sum_all)} h)" if puffer else "")
            add("P-H", "rechnen", f"Zeile {t['line']}",
                f"Gesamtsumme {fmt(t['hours'])} h passt nicht zu den Phasen ({erwartet}).")
    if len(totals) > 1:
        add("E", "rechnen", "Zeitplanung",
            "Mehrere Gesamtsummen (" + ", ".join(fmt(t["hours"]) + " h" for t in totals) +
            "). Der Antrag braucht eine eindeutige Summe.")
    if puffer and totals and abs(max(t["hours"] for t in totals) - sum_all) > 1e-9 and len(totals) == 1:
        add("E", "rechnen", "Zeitplanung", "Puffer steht im Plan, ist aber nicht in der Gesamtsumme enthalten.")

    # Tabellen
    tables = parse_tables(lines)
    for t in tables:
        for st in t["subtotals"]:
            add("P-H", "rechnen", f"Zeile {st['line']}",
                f"Tabelle: Phase „{st['label']}“ nennt {fmt(st['hours'])} h, die {st['art']} ergeben {fmt(st['sum'])} h.")
        if t["total"] and abs(t["total"]["hours"] - t["sum"]) > 1e-9:
            add("P-H", "rechnen", f"Zeile {t['total']['line']}",
                f"Tabelle: Summenzeile {fmt(t['total']['hours'])} h, Zeilen ergeben {fmt(t['sum'])} h.")

    # Rahmen
    candidates = [t["hours"] for t in totals] + [t["total"]["hours"] for t in tables if t["total"]]
    if not candidates and phases:
        candidates = [sum_all]
    if not candidates and tables:
        candidates = [t["sum"] for t in tables]
    gesamt = max(candidates) if candidates else None
    if gesamt is None:
        add("P-A", "rahmen", "Zeitplanung",
            "Keine Stundenangaben erkannt. Zeitplanung mit Stunden je Phase ist Pflichtinhalt (VO § 20). "
            "Bei PDF/DOCX: Stunden mit Einheit (h, Std., Stunden) angeben oder Quelldatei prüfen.")
    elif gesamt > max_h + 1e-9:
        add("P-A", "rahmen", "Zeitplanung", f"Gesamtaufwand {fmt(gesamt)} h überschreitet den Rahmen von {fmt(max_h)} h.")

    # Phasen aus Zeitplantabellen (Listen- und Tabellenformat nebeneinander werden beide gezeigt)
    tab_phases = [p for t in tables for p in t["phases"]]

    # Anteil Dokumentation (nur Information)
    leaves = [c for p in phases for c in (p["children"] or [p])]
    doc_h = sum(c["hours"] for c in leaves if re.search(r"dokumentation", c["text"], re.I))
    doc_h += sum(p["hours"] for p in tab_phases if re.search(r"dokumentation", p["text"], re.I))

    for no, title in empty_sections(lines):
        add("E", "leeres_feld", f"Zeile {no}", f"Feld „{title}“ ist leer.")

    # Themenabdeckung
    lower = text.lower()
    coverage = {}
    for key, label, pat, stufe in TOPICS:
        hit = re.search(pat, lower)
        coverage[key] = bool(hit)
        if not hit:
            add(stufe, "inhalt", "Inhalt", f"Kein Hinweis gefunden: {label}.")

    # Präsentationsmittel
    pm_text = praesentation_abschnitt(text)
    if unverneint(pm_text, MOBIL_RE):
        add("P-H", "praesentation", "Präsentationsmittel", "Mobile Geräte außer dem Laptop sind in der Prüfung zu deaktivieren.")
    if unverneint(pm_text, NETZ_RE):
        add("P-H", "praesentation", "Präsentationsmittel", "Kein Internet/WLAN in der Prüfung. Offline-Variante vorsehen.")

    # Text-Hygiene
    for m in DOUBLE_WORD_RE.finditer(text):
        no = text.count("\n", 0, m.start()) + 1
        add("P-H", "text", f"Zeile {no}", f"Doppeltes Wort „{m.group(1)}“.")
    for m in DOUBT_RE.finditer(text):
        no = text.count("\n", 0, m.start()) + 1
        add("E", "text", f"Zeile {no}", f"Zweifel/Alternative im Antragstext („{m.group(0).strip()}“). Vor Einreichung klären.")
    ph = [{"typ": m.group(1), "text": m.group(2).strip()} for m in PLACEHOLDER_RE.finditer(text)]

    return {
        "gesamt_stunden": gesamt,
        "rahmen_stunden": max_h,
        "phasen": [{"zeile": p["line"], "text": p["text"], "stunden": p["hours"],
                    "teilaufgaben_summe": sum(c["hours"] for c in p["children"]) if p["children"] else None}
                   for p in phases] +
                  [{"zeile": p["line"], "text": p["text"], "stunden": p["hours"], "teilaufgaben_summe": p["teil"]}
                   for p in tab_phases],
        "gesamtzeilen": [{"zeile": t["line"], "stunden": t["hours"]} for t in totals],
        "tabellen_gesamt": [t["total"]["hours"] for t in tables if t["total"]],
        "doku_stunden": doc_h or None,
        "abdeckung": coverage,
        "platzhalter": ph,
        "befunde": findings,
    }


def rechnung_belastbar(r: dict, converted: bool) -> bool:
    """False, wenn die Stundensumme nur aus Bruchstücken eines extrahierten Textes stammt.

    Aus PDFs kommen Tabellen als Fließtext an. Ohne erkannte Gesamt- oder Summenzeile wäre der
    gemeldete Gesamtaufwand eine Zufallssumme einzelner Zeilen (z. B. 15 h statt 40 h) – dann
    lieber nichts behaupten als falsch entwarnen.
    """
    return not converted or bool(r["gesamtzeilen"]) or bool(r["tabellen_gesamt"])


PDF_HINWEIS = " Aus PDF-Text abgeleitet (Tabellen kommen als Fließtext an): am Original prüfen."


def pdf_abwerten(befunde: list[dict]) -> list[dict]:
    """Rechenbefunde aus PDF-Text sind Hinweise, keine Feststellungen.

    pdftotext liefert Tabellenzeilen als Bruchstücke; Phasen- und Teilsummen daraus können
    doppelt zählen (z. B. 78 h statt 40 h). Die Gesamtzeile und die Rahmenprüfung bleiben
    gültig, Summenvergleiche werden auf Stufe E gesetzt und lösen keinen Exit 1 aus.
    """
    out = []
    for f in befunde:
        if f["kategorie"] == "rechnen":
            if f["befund"].startswith("Puffer steht im Plan"):
                continue
            f = {**f, "stufe": "E", "befund": f["befund"] + PDF_HINWEIS}
        out.append(f)
    return out


NICHT_BELASTBAR = ("Im extrahierten Text wurde keine Gesamt- oder Summenzeile mit Stunden erkannt; "
                   "eine Stundensumme wäre nicht belastbar. Quelldatei (Markdown oder DOCX) prüfen "
                   "oder die Gesamtzeile mit Einheit schreiben („Gesamt: 40 Stunden“).")


def exit_code(befunde: list[dict], strict: bool) -> tuple[int, str]:
    """Exit-Code-Vertrag, siehe Modul-Docstring."""
    calc = [f for f in befunde if f["kategorie"] in KAT_CALC and f["stufe"] in ("P-A", "P-H")]
    if calc:
        return 1, "Rechen- oder Rahmenbefund (P-A/P-H)"
    if strict:
        other = [f for f in befunde if f["stufe"] in ("P-A", "P-H", "V")]
        if other:
            return 1, "--strict: Befund der Stufe P-A, P-H oder V"
    return 0, "kein Rechen-/Rahmenbefund; kein Urteil über die Genehmigungsfähigkeit"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("datei")
    ap.add_argument("--max-stunden", type=float, default=40.0, help="Stundenrahmen (FISI Leipzig: 40)")
    ap.add_argument("--strict", action="store_true", help="Exit 1 auch bei Befunden der Stufen P-A, P-H, V")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        loaded = load(Path(args.datei))
    except LoadError as e:
        msg = str(e)
        if args.json:
            print(json.dumps({"exit_code": 2, "fehler": msg}, ensure_ascii=False))
        else:
            print(f"Fehler: {msg}\nEs wurde nichts geprüft (Exit-Code 2).", file=sys.stderr)
        return 2
    r = analyse(loaded.text, args.max_stunden)
    if not rechnung_belastbar(r, loaded.converted):
        if args.json:
            print(json.dumps({"exit_code": 2, "fehler": NICHT_BELASTBAR,
                              "quelle": {"format": loaded.fmt, "konvertiert": True, "warnungen": loaded.warnings}},
                             ensure_ascii=False))
        else:
            print(f"Fehler: {NICHT_BELASTBAR}\nEs wurde nichts geprüft (Exit-Code 2).", file=sys.stderr)
        return 2
    if loaded.fmt == "PDF":
        r["befunde"] = pdf_abwerten(r["befunde"])
    code, grund = exit_code(r["befunde"], args.strict)
    r.update({
        "profil": PROFIL.format(h=fmt(args.max_stunden)),
        "quelle": {"format": loaded.fmt, "konvertiert": loaded.converted, "warnungen": loaded.warnings},
        "exit_code": code,
        "exit_grund": grund,
    })
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return code
    g = r["gesamt_stunden"]
    print(f"Profil: {r['profil']}. Andere Berufe/Kammern: --max-stunden und Regeln prüfen.")
    for w in loaded.warnings:
        print(f"WARNUNG: {w}")
    print(f"Gesamtaufwand: {fmt(g) + ' h' if g is not None else 'nicht erkannt'} (Rahmen {fmt(args.max_stunden)} h; weniger ist kein Fehler)")
    for ph in r["phasen"]:
        extra = f", Teilaufgaben {fmt(ph['teilaufgaben_summe'])} h" if ph["teilaufgaben_summe"] is not None else ""
        print(f"  Z{ph['zeile']}: {fmt(ph['stunden'])} h{extra} – {ph['text'][:70]}")
    if r["doku_stunden"]:
        print(f"Dokumentation im Zeitplan: {fmt(r['doku_stunden'])} h (nur Information)")
    print("\nBefunde (Stufe nach references/antragspruefung-leipzig.md):")
    for f in r["befunde"] or [{"stufe": "-", "stelle": "-", "befund": "keine"}]:
        print(f"  [{f['stufe']}] {f['stelle']}: {f['befund']}")
    if r["platzhalter"]:
        print(f"\nOffene Platzhalter: {len(r['platzhalter'])}")
    print(f"\nExit-Code {code}: {grund}.")
    print("Exit-Code 0 bedeutet NICHT „Antrag bestanden“. Heuristik – ersetzt weder /fisi-ihk noch ein Review.")
    return code


if __name__ == "__main__":
    sys.exit(main())
