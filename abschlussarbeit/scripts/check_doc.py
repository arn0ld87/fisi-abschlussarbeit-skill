#!/usr/bin/env python3
"""Mechanische Prüfung einer Facharbeit/Projektdokumentation (Markdown).

Prüft: offene Platzhalter, Floskeln, Absätze ohne prüfbaren Beleg, Überschriftennummerierung,
Abbildungs-/Tabellenbeschriftungen und Verweise, Summenzeilen in Tabellen,
mögliche Geheimnisse, Umfang (Wörter, geschätzte Seiten).

Ersetzt kein fachliches Review – liefert Befunde, die ein Mensch bewertet.

Eingabeformate: .md/.txt direkt; .docx/.odt/.rtf/.html über Pandoc; .pdf über pdftotext
(nur mit Textebene). Bei konvertierten Formaten steht eine Warnung in der Ausgabe: Tabellen,
Layout, Seitenzahlen und Bildbeschriftungen können verloren gehen oder sich ändern.

EXIT-CODE-VERTRAG (mechanische Heuristik, kein Urteil über die Qualität):
  0  Lauf erfolgreich. Befunde stehen im Bericht; Exit 0 heißt NICHT "Dokument abgabefertig".
  1  Nur mit --strict: offene Platzhalter oder mögliche Geheimnisse gefunden.
  2  Eingabe- oder Umgebungsfehler (Datei fehlt, nicht lesbar, Format nicht unterstützt,
     Konverter fehlt, PDF ohne Textebene). Es wurde nichts geprüft.
  Rechenfehler in Summenzeilen, Gliederungs-, Beschriftungs- und Floskelbefunde ändern den
  Exit-Code nicht; sie stehen im Bericht bzw. in der JSON-Ausgabe.

Aufruf:
  python3 check_doc.py dokument.md [--min-pages 15] [--max-pages 25] [--json] [--strict]
  python3 check_doc.py dokument.docx   # benötigt pandoc
  python3 check_doc.py dokument.pdf    # benötigt pdftotext (poppler)
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _textload import LoadError, load  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\[\[(OFFEN|NACHWEIS|QUELLE|PRÜFEN|PRUEFEN)\s*:?\s*([^\]]*)\]\]")

# Floskeln und Muster, die Inhalt vortäuschen. (Muster, Hinweis)
PHRASES = [
    (r"in der heutigen (digitalen )?(welt|zeit)", "Leerer Einstieg – direkt mit dem betrieblichen Problem beginnen"),
    (r"im zeitalter der digitalisierung", "Leerer Einstieg"),
    (r"spielt\b.{0,40}?\beine (entscheidende|zentrale|wichtige|immer größere) rolle", "Sagen, was es konkret bewirkt"),
    (r"\bnahtlos(e|en|er)?\b", "Messbare Eigenschaft statt Werbewort"),
    (r"\bganzheitlich(e|en|er)?\b", "Konkretisieren"),
    (r"\bzukunftssicher(e|en|er)?\b", "Begründen, wofür und wie lange"),
    (r"\bstate[- ]of[- ]the[- ]art\b", "Konkrete Version/Eigenschaft nennen"),
    (r"\bvollumfänglich\b", "Mit Soll-Ist-Vergleich belegen"),
    (r"\boptimal(e|en|er)?\b", "Optimal bezogen worauf? Kriterium nennen"),
    (r"\bsynergie", "Managementfloskel"),
    (r"mehrwert (schaffen|generieren|bieten)", "Konkreten Nutzen nennen"),
    (r"zusammenfassend lässt sich (sagen|festhalten)", "Aussage direkt formulieren"),
    (r"es lässt sich festhalten", "Aussage direkt formulieren"),
    (r"nicht nur .{3,60} sondern auch", "Stilmuster – sparsam verwenden"),
    (r"\brobust(e|en|er)?\b", "Belegen (Ausfallszenario, Test)"),
    (r"\bnachhaltig(e|en|er)?\b", "Konkretisieren"),
    (r"\bstakeholder\b", "Konkrete Personen/Rollen nennen"),
    (r"erfolgreich (umgesetzt|implementiert|abgeschlossen|durchgeführt)", "Erfolg mit Test/Nachweis belegen"),
    (r"reibungslos", "Belegen oder streichen"),
    (r"\bmehrwert\b", "Konkreten Nutzen nennen"),
    (r"(hohe|hoher|hohen) skalierbarkeit", "Skalierbar bis wohin? Messgröße nennen"),
    (r"\bäußerst\b", "Verstärker ohne Inhalt"),
    (r"erwartungen (übertroffen|übertrifft)", "Unbelegte Erfolgsbehauptung"),
]

# Gruppe "wert" ist der mutmaßliche Geheimwert. Geprüft wird der Wert, nicht die ganze Zeile:
# „Passwort: <im Passwortmanager>“ ist ein Verweis, „Kennwort: Sommer2026! … <Tresor>“ ein Fund.
# Der Schlüsselname darf Teil eines Variablennamens sein (MYSQL_ROOT_PASSWORD, API_KEY_PROD) und
# in Markdown-Auszeichnung stehen (**Passwort:** …), aber kein längeres Wort (Passwortrichtlinie).
_KEY = r"(?:passwor[td]|kennwort|pwd|secret|api[_-]?key|token|psk)"
SECRET_PATTERNS = [
    (r"-----BEGIN (RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----", "Privater Schlüssel im Dokument"),
    (r"(?i)(?<![\w])(?:\w+_)?" + _KEY + r"(?:_\w+)?[*_`]*\s*[:=]\s*[*_`\s]*(?P<wert>\S{4,})",
     "Mögliches Passwort/Secret im Klartext"),
    (r"://[^/\s:@]+:(?P<wert>[^@\s/]{4,})@", "Zugangsdaten in einer URL"),
]
SECRET_COLUMN_RE = re.compile(r"(?i)^" + _KEY + r"$")
KEIN_WERT = {"siehe", "laut", "mindestens", "maximal", "keiner", "keine", "kein", "none", "null", "nicht",
             "wird", "über", "ueber", "per", "via", "vom", "nach", "gemäß", "gemaess", "liegt", "steht",
             "entfällt", "leer", "unbekannt", "geheim", "geschwärzt"}


def ist_verweis(wert: str) -> bool:
    """True, wenn der Wert ein Platzhalter oder eine Schwärzung ist und kein Geheimnis."""
    w = wert.lstrip("`\"'„“*_")
    if w.startswith(("[[", "<", "{{", "${", "$(")) or "***" in wert:
        return True
    kern = w.strip("`\"'“”.,;")
    if kern.lower() in KEIN_WERT:
        return True  # „Passwort: siehe Passwortmanager“, „Token: keiner“
    # $DB_PASSWORD ist eine Variable, $Sommer2026! ein Kennwort, das mit $ beginnt.
    return bool(re.fullmatch(r"\$[A-Za-z_][A-Za-z0-9_]*", kern)) or set(kern) <= set("xX*•·…-")

UNNUMBERED_OK = {
    "inhaltsverzeichnis", "abbildungsverzeichnis", "tabellenverzeichnis", "abkürzungsverzeichnis",
    "quellenverzeichnis", "literaturverzeichnis", "quellen", "literatur", "anhang", "anlagen",
    "glossar", "erklärung", "eigenständigkeitserklärung", "persönliche erklärung", "deckblatt",
    "änderungshistorie", "versionshistorie", "dokumentinformationen",
    "hilfsmittel", "anlagenverzeichnis", "kundendokumentation", "administratordokumentation",
    "glossar und abkürzungsverzeichnis",
}

MIN_WOERTER_ABSATZ = 40  # ab dieser Länge sollte ein Absatz etwas Prüfbares enthalten
WORDS_PER_PAGE = 330  # grobe Schätzung: 11–12 pt, 1,5-zeilig, mit Überschriften/Tabellen


def strip_code(lines: list[str]) -> list[tuple[int, str, bool]]:
    """(Zeilennummer, Text, ist_code) – Codeblöcke markieren."""
    out, in_code = [], False
    for i, line in enumerate(lines, 1):
        if line.strip().startswith("```") or line.strip().startswith("~~~"):
            in_code = not in_code
            out.append((i, line, True))
            continue
        out.append((i, line, in_code))
    return out


def front_matter_end(lines: list[str]) -> int:
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() in {"---", "..."}:
                return i + 1
    return 0


EINHEIT = r"(?:€|eur|%|h|std\.?|stunden?|min\.?|minuten|tage?|pt|stk\.?|stück|gb|tb|mb)"


def parse_number(cell: str) -> float | None:
    """Zahl aus einer Tabellenzelle, auch mit Einheit oder „ca.“ („2 Std.“, „ca. 2 h“, „1.200,50 €“)."""
    s = cell.strip().replace("*", "").strip()
    m = re.fullmatch(r"(?i)(?:ca\.?|etwa|rund|~|≈)?\s*(-?[\d.,\s]*\d)\s*" + EINHEIT + r"?", s)
    if not m:
        return None
    s = m.group(1).strip()
    if not re.fullmatch(r"-?[\d.\s]*\d(,\d+)?|-?\d+(\.\d+)?", s):
        return None
    if "," in s:
        s = s.replace(".", "").replace(" ", "").replace(",", ".")
    else:
        # 1.200 als Tausendertrennzeichen erkennen
        if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
            s = s.replace(".", "")
        s = s.replace(" ", "")
    try:
        return float(s)
    except ValueError:
        return None


SUMROW_RE = re.compile(r"(?i)^\W*(zwischensumme|teilsumme|summe|gesamt(?:summe|kosten|aufwand|betrag|stunden|preis|zeit|dauer)?"
                       r"|total|insgesamt|[Σ∑])(?=\W|$)")


def table_blocks(rows: list[tuple[int, str, bool]]) -> list[list[tuple[int, list[str]]]]:
    """Markdown-Tabellen außerhalb von Codeblöcken als Listen (Zeilennummer, Zellen), ohne Trennzeile."""
    out, cur = [], []
    for n, line, code in rows + [(0, "", False)]:
        if not code and line.strip().startswith("|"):
            if not re.fullmatch(r"\s*\|?[\s:\-|]+\|?\s*", line):
                cur.append((n, [c.strip() for c in line.strip().strip("|").split("|")]))
        else:
            if len(cur) >= 2:
                out.append(cur)
            cur = []
    return out


def check_tables(rows: list[tuple[int, str, bool]]) -> list[dict]:
    """Findet Markdown-Tabellen mit Summen-/Gesamtzeile und rechnet nach."""
    findings, table = [], []

    def evaluate(tbl):
        body = [(n, [c.strip() for c in l.strip().strip("|").split("|")]) for n, l in tbl
                if not re.fullmatch(r"\s*\|?[\s:\-|]+\|?\s*", l)]
        if len(body) < 3:
            return
        header, data = body[0], body[1:]

        def sumrow(cells):
            # Beschriftung steht in der ersten Spalte, bei Tabellen mit Nr.-Spalte in der zweiten
            return next((m for c in cells[:2] if (m := SUMROW_RE.match(re.sub(r"[*_`]", "", c)))), None)

        marks = [sumrow(cells) for _, cells in data]
        sum_idx = [i for i, m in enumerate(marks) if m and i > 0]
        prev = -1
        for i in sum_idx:
            n, cells = data[i]
            teil = marks[i].group(1).lower() in ("zwischensumme", "teilsumme") or i != sum_idx[-1]
            # Zwischensumme: nur die Zeilen seit der letzten Summenzeile. Endsumme: alle Wertzeilen.
            basis = [r for j, (_, r) in enumerate(data[:i]) if not marks[j] and (j > prev or not teil)]
            for col in range(len(cells)):
                total = parse_number(cells[col])
                if total is None:
                    continue
                vals = [parse_number(r[col]) for r in basis if col < len(r)]
                vals = [v for v in vals if v is not None]
                if len(vals) < 2:
                    continue
                s = sum(vals)
                if abs(s - total) > max(0.01, abs(total) * 0.001):
                    colname = header[1][col] if col < len(header[1]) else f"Spalte {col+1}"
                    findings.append({"line": n, "column": colname, "expected": round(s, 2), "stated": total})
            prev = i

    for n, line, code in rows:
        if not code and line.strip().startswith("|"):
            table.append((n, line))
        else:
            if table:
                evaluate(table)
            table = []
    if table:
        evaluate(table)
    return findings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--max-pages", type=float, help="Seitenlimit (nur wenn verifiziert/vorgegeben)")
    ap.add_argument("--min-pages", type=float, help="Mindestumfang (nur wenn verifiziert/vorgegeben)")
    ap.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    ap.add_argument("--strict", action="store_true", help="Exit 1 bei offenen Platzhaltern oder Geheimnissen")
    args = ap.parse_args()

    path = Path(args.file)
    try:
        loaded = load(path)
    except LoadError as e:
        if args.json:
            print(json.dumps({"exit_code": 2, "fehler": str(e)}, ensure_ascii=False))
        else:
            print(f"Fehler: {e}\nEs wurde nichts geprüft (Exit-Code 2).", file=sys.stderr)
        return 2
    text = loaded.text
    lines = text.splitlines()
    fm = front_matter_end(lines)
    rows = strip_code(lines)
    prose = [(n, l) for n, l, code in rows if not code and n > fm]

    # Platzhalter (auch in Code relevant)
    placeholders = []
    for n, l, _ in rows:
        for m in PLACEHOLDER_RE.finditer(l):
            placeholders.append({"line": n, "type": m.group(1).replace("PRUEFEN", "PRÜFEN"),
                                 "text": m.group(2).strip()[:100]})

    # Floskeln
    phrases = []
    for n, l in prose:
        low = l.lower()
        for pat, hint in PHRASES:
            m = re.search(pat, low)
            if m:
                phrases.append({"line": n, "match": m.group(0), "hint": hint})

    # Ergebnisbehauptungen ohne Belegverweis (Heuristik)
    evidence_ref = re.compile(r"\[\[|Abb\.|Abbildung|Tabelle|Tab\.|Anlage|Anhang|Testprotokoll|\bT\d{2}\b|\(\w[^)]*\d{4}\)")
    claims = []
    for n, l in prose:
        if l.lstrip().startswith(("|", "#", "!")):
            continue
        if re.search(r"\d+([,.]\d+)?\s*(%|prozent)", l, re.I) and \
                re.search(r"reduziert|gesenkt|gesteigert|verbessert|stieg|sank|erhöht|verringert|beschleunigt", l, re.I) \
                and not evidence_ref.search(l):
            claims.append({"line": n, "hint": "Kennzahl/Verbesserung ohne Verweis auf Messung oder Quelle"})
        if re.search(r"[„\"][^“\"]{15,}[“\"]\s*,?\s*(so|sagte|erklärte|laut)\b", l) and not evidence_ref.search(l):
            claims.append({"line": n, "hint": "Wörtliche Aussage einer Person ohne Beleg (Protokoll, E-Mail)"})
        if re.search(r"\blaut (gartner|studie|umfrage|statistik)", l, re.I) and not evidence_ref.search(l):
            claims.append({"line": n, "hint": "Quellenbehauptung ohne Quellenangabe"})

    # Absätze ohne prüfbaren Beleg: Kandidaten für „Was ist die Aussage, was der Beleg?“
    # (Vorgehen in references/schreibstil.md). Hinweis, kein Urteil: Definitionen und
    # Überleitungen dürfen ohne Beleg stehen.
    beleg = re.compile(r"\d|`|\[\[|\b(Abb\.|Abbildung|Tab\.|Tabelle|Anlage|Anhang|Testprotokoll|Protokoll)\b")
    unbelegt, block = [], []
    for n, l in prose + [(0, "")]:
        if l.strip():
            block.append((n, l))
            continue
        if block and not re.match(r"\s*([|#>!<]|[-*+]\s|\d+[.)]\s)", block[0][1]):
            absatz = " ".join(x.strip() for _, x in block)
            woerter = len(absatz.split())
            if woerter >= MIN_WOERTER_ABSATZ and not beleg.search(absatz):
                unbelegt.append({"line": block[0][0], "words": woerter, "start": absatz[:80]})
        block = []

    # Geheimnisse und öffentliche IPs
    secrets = []
    for n, l, _ in rows:
        fund = None
        for pat, hint in SECRET_PATTERNS:
            for m in re.finditer(pat, l):
                wert = m.groupdict().get("wert")
                if wert is None or not ist_verweis(wert):
                    fund = hint
                    break
            if fund:
                secrets.append({"line": n, "hint": fund})
                break
        for ip in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", l):
            try:
                addr = ipaddress.ip_address(ip)
            except ValueError:
                continue
            if addr.is_global and not ip.startswith(("192.0.2.", "198.51.100.", "203.0.113.")):
                secrets.append({"line": n, "hint": f"Öffentliche IP {ip} – anonymisieren? (Doku-Netze: 192.0.2.0/24 u. a.)"})

    # Geheimnisse in Tabellenspalten („| Benutzer | Passwort |“)
    for tbl in table_blocks(rows):
        cols = [k for k, c in enumerate(tbl[0][1]) if SECRET_COLUMN_RE.match(re.sub(r"[*_`]", "", c).strip())]
        for n, cells in tbl[1:]:
            for k in cols:
                wert = cells[k].strip() if k < len(cells) else ""
                if len(wert) >= 4 and not ist_verweis(wert.split()[0]) and not any(s["line"] == n for s in secrets):
                    secrets.append({"line": n, "hint": "Mögliches Passwort in einer Tabellenspalte"})
    secrets.sort(key=lambda s: s["line"])

    # Überschriften
    headings, heading_issues = [], []
    for n, l in prose:
        m = re.match(r"^(#{1,6})\s+(.*)$", l)
        if m:
            headings.append((n, len(m.group(1)), m.group(2).strip()))
    numbered = []
    for n, lvl, title in headings:
        mm = re.match(r"^(\d+(?:\.\d+)*)\.?\s+", title)
        if mm:
            numbered.append((n, [int(x) for x in mm.group(1).split(".")], title))
        elif lvl > 1 and title.lower().strip(" :") not in UNNUMBERED_OK and numbered:
            heading_issues.append({"line": n, "issue": f"Unnummerierte Überschrift: '{title[:60]}'"})
    prev = None
    for n, nums, title in numbered:
        if prev is not None:
            ok = False
            for depth in range(min(len(prev), len(nums))):
                if nums[:depth] == prev[:depth] and len(nums) == depth + 1 and nums[depth] == prev[depth] + 1:
                    ok = True
            if len(nums) == len(prev) + 1 and nums[:-1] == prev and nums[-1] == 1:
                ok = True
            if not ok:
                heading_issues.append({"line": n, "issue": f"Nummerierungssprung: {'.'.join(map(str, prev))} → {'.'.join(map(str, nums))}"})
        elif nums != [1] and nums[-1] != 1:
            heading_issues.append({"line": n, "issue": f"Gliederung beginnt bei {'.'.join(map(str, nums))} – Auszug? Sonst Nummerierung prüfen"})
        prev = nums
    # Einzelne Unterkapitel (1.1 ohne 1.2)
    from collections import Counter
    parents = Counter(tuple(nums[:-1]) for _, nums, _ in numbered if len(nums) > 1)
    for parent, cnt in parents.items():
        if cnt == 1:
            heading_issues.append({"line": None, "issue": f"Kapitel {'.'.join(map(str, parent))} hat nur ein Unterkapitel (Gliederungsregel: mind. zwei)"})

    # Abbildungen und Tabellen
    figures, fig_issues = set(), []
    for n, l in prose:
        for alt in re.findall(r"!\[([^\]]*)\]\(", l):
            m = re.match(r"\s*Abb(?:\.|ildung)\s*(\d+)", alt)
            if m:
                figures.add(int(m.group(1)))
            else:
                fig_issues.append({"line": n, "issue": "Bild ohne Beschriftung 'Abb. N: …'"})
        for m in re.finditer(r"^\s*(?:\*\*)?Abb(?:\.|ildung)\s*(\d+)\s*:", l):
            figures.add(int(m.group(1)))
    tables_cap = set()
    for n, l in prose:
        m = re.match(r"^\s*(?::\s*|\*\*)?Tab(?:\.|elle)\s*(\d+)\s*:", l)
        if m:
            tables_cap.add(int(m.group(1)))
    # Tabellen zählen
    tbl_count, in_tbl = 0, False
    for n, l in prose:
        is_row = l.strip().startswith("|")
        if is_row and not in_tbl:
            tbl_count += 1
        in_tbl = is_row
    refs_fig = {int(x) for _, l in prose for x in re.findall(r"(?:Abb\.|Abbildung)\s*(\d+)(?!\s*:)", l)}
    refs_tab = {int(x) for _, l in prose for x in re.findall(r"(?:Tab\.|Tabelle)\s*(\d+)(?!\s*:)", l)}
    for f in sorted(refs_fig - figures):
        fig_issues.append({"line": None, "issue": f"Verweis auf Abb. {f}, aber keine Abbildung mit dieser Nummer"})
    for f in sorted(figures - refs_fig):
        fig_issues.append({"line": None, "issue": f"Abb. {f} wird im Text nicht referenziert"})
    for t in sorted(refs_tab - tables_cap):
        fig_issues.append({"line": None, "issue": f"Verweis auf Tabelle {t}, aber keine Tabelle mit dieser Beschriftung"})
    if tbl_count > len(tables_cap):
        fig_issues.append({"line": None, "issue": f"{tbl_count} Tabellen, aber nur {len(tables_cap)} mit Beschriftung 'Tabelle N: …' (bei IHK-Doku empfohlen)"})

    sums = check_tables(rows)

    # Umfang
    body_text = "\n".join(l for n, l in prose)
    words = len(re.findall(r"\b\w+\b", re.sub(r"[#|*_`>\-]", " ", body_text)))
    pages = round(words / WORDS_PER_PAGE, 1)

    # Ich-Form vs. neutrale Form
    ich = len(re.findall(r"\b(ich|mir|mich|meine?[nmrs]?)\b", body_text, re.I))
    neutral = len(re.findall(r"\b(der prüfling|der auszubildende|die auszubildende|der umschüler|die umschülerin|der autor)\b", body_text, re.I))

    result = {
        "file": str(path), "words": words, "estimated_pages": pages,
        "placeholders": placeholders, "phrases": phrases, "secrets": secrets, "unsupported_claims": claims,
        "paragraphs_without_evidence": unbelegt,
        "heading_issues": heading_issues, "figure_table_issues": fig_issues,
        "sum_mismatches": sums, "perspective": {"ich_form": ich, "neutral": neutral},
        "quelle": {"format": loaded.fmt, "konvertiert": loaded.converted, "warnungen": loaded.warnings},
    }
    if args.max_pages and pages > args.max_pages:
        result["length_warning"] = f"Geschätzt {pages} Seiten > Limit {args.max_pages} (Schätzung, im exportierten PDF prüfen)"
    if args.min_pages and pages < args.min_pages:
        result["length_warning"] = f"Geschätzt {pages} Seiten, unter dem Mindestumfang {args.min_pages} (Schätzung, im exportierten PDF prüfen)"

    code = 1 if (args.strict and (placeholders or secrets)) else 0
    result["exit_code"] = code
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"# check_doc: {path.name}\n")
        for w in loaded.warnings:
            print(f"WARNUNG: {w}")
        print(f"Umfang: {words} Wörter, ca. {pages} Seiten Fließtext (Schätzung, {WORDS_PER_PAGE} Wörter/Seite)")
        if "length_warning" in result:
            print(f"WARNUNG: {result['length_warning']}")
        print(f"Perspektive: Ich-Form {ich}× / neutrale Form {neutral}×" +
              (" – uneinheitlich?" if ich and neutral else ""))

        def section(title, items, fmt):
            print(f"\n## {title} ({len(items)})")
            for it in items:
                print("- " + fmt(it))

        by_type = Counter(p["type"] for p in placeholders)
        section("Offene Platzhalter " + (str(dict(by_type)) if by_type else ""), placeholders,
                lambda p: f"Z. {p['line']}: [[{p['type']}]] {p['text']}")
        section("Mögliche Geheimnisse / sensible Daten", secrets, lambda s: f"Z. {s['line']}: {s['hint']}")
        section("Behauptungen ohne Belegverweis (Heuristik)", claims, lambda c: f"Z. {c['line']}: {c['hint']}")
        section("Rechenfehler in Summenzeilen", sums,
                lambda s: f"Z. {s['line']}: Spalte '{s['column']}' – angegeben {s['stated']}, berechnet {s['expected']}")
        section("Gliederung", heading_issues, lambda h: (f"Z. {h['line']}: " if h['line'] else "") + h["issue"])
        section("Abbildungen/Tabellen", fig_issues, lambda h: (f"Z. {h['line']}: " if h['line'] else "") + h["issue"])
        section("Absätze ohne prüfbaren Beleg (Kandidaten: Was ist die Aussage, was der Beleg?)", unbelegt,
                lambda u: f"Z. {u['line']}: {u['words']} Wörter – „{u['start']}…“")
        section("Floskeln", phrases, lambda p: f"Z. {p['line']}: „{p['match']}“ – {p['hint']}")
        print("\nHinweis: Mechanische Prüfung. Exit-Code 0 heißt nicht „abgabefertig“. Fachliche Richtigkeit, Eigenleistung und Vorgabenkonformität prüft das Review.")

    return code


if __name__ == "__main__":
    sys.exit(main())
