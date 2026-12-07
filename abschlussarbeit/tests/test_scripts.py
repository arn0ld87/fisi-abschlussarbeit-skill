#!/usr/bin/env python3
"""Regressionstests für die Skripte. Aufruf: python3 tests/test_scripts.py"""
import collections
import json
import os
import re
import subprocess
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"


TYPST = os.environ.get("TYPST") or shutil.which("typst")
PDF_WERKZEUGE = bool(shutil.which("pandoc") and shutil.which("pdftotext") and TYPST)
PDF_SKIP = "pandoc, pdftotext oder typst fehlt"


def export(quelle, fmt, ziel, **env):
    """Ruft scripts/export.sh auf; TYPST und TOC=0 sind vorbelegt, env überschreibt (None entfernt)."""
    e = {**os.environ, "TOC": "0"}
    if TYPST:
        e["TYPST"] = TYPST
    for k, v in env.items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    return subprocess.run(["bash", str(ROOT / "scripts/export.sh"), str(quelle), fmt, str(ziel)],
                          capture_output=True, text=True, env=e)


def check(name):
    out = subprocess.run([sys.executable, str(ROOT / "scripts/check_doc.py"), str(FIX / name), "--json"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def wirt(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts/wirtschaftlichkeit.py"), *args],
                          capture_output=True, text=True, check=True).stdout


class CheckDoc(unittest.TestCase):
    def test_techfehler(self):
        r = check("techfehler-doku.md")
        self.assertTrue(any(s["expected"] == 41 for s in r["sum_mismatches"]), "Zeitplan-Summe 41≠40")
        self.assertTrue(r["secrets"], "Passwort im Klartext")
        hits = " ".join(p["match"] for p in r["phrases"])
        for w in ["heutigen digitalen welt", "entscheidende rolle", "vollumfänglich", "zukunftssicher"]:
            self.assertIn(w, hits)

    def test_schwacher_antrag(self):
        r = check("schwacher-antrag.md")
        self.assertTrue(any(s["expected"] == 37 for s in r["sum_mismatches"]))

    def test_formmaengel(self):
        r = check("gute-doku-formmaengel.md")
        issues = " ".join(h["issue"] for h in r["heading_issues"])
        self.assertIn("2 → 4", issues)
        self.assertIn("6 → 8", issues)
        self.assertIn("nur ein Unterkapitel", issues)
        fig = " ".join(h["issue"] for h in r["figure_table_issues"])
        self.assertIn("Bild ohne Beschriftung", fig)
        self.assertIn("Abb. 2", fig)
        self.assertEqual(len(r["placeholders"]), 1)
        self.assertFalse(r["sum_mismatches"], "Summe 39 ist korrekt")

    def test_ki_text(self):
        r = check("ki-text-ohne-nachweise.md")
        self.assertGreaterEqual(len(r["unsupported_claims"]), 3)
        self.assertGreaterEqual(len(r["phrases"]), 5)

    def test_beispiele_sauber(self):
        for f in (ROOT / "examples").glob("*.md"):
            out = json.loads(subprocess.run([sys.executable, str(ROOT / "scripts/check_doc.py"), str(f), "--json"],
                                            capture_output=True, text=True, check=True).stdout)
            self.assertFalse(out["sum_mismatches"], f.name)
            self.assertFalse(out["secrets"], f.name)


def antrag(path, *extra):
    p = subprocess.run([sys.executable, str(ROOT / "scripts/check_antrag.py"), str(path), "--json", *extra],
                       capture_output=True, text=True)
    out = json.loads(p.stdout)
    assert out["exit_code"] == p.returncode, "JSON-exit_code muss dem Prozess-Exit-Code entsprechen"
    return p.returncode, out


def doc(path, *extra):
    p = subprocess.run([sys.executable, str(ROOT / "scripts/check_doc.py"), str(path), "--json", *extra],
                       capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


def befund_text(r):
    return " ".join(f["befund"] for f in r["befunde"])


GOOD = (FIX / "antrag-gut-liste.md").read_text(encoding="utf-8")


class CheckAntrag(unittest.TestCase):
    """Befunde, Stufen und Fehlerbehandlung von check_antrag.py (Heuristik, siehe Exit-Code-Vertrag)."""

    def test_listenformat_fehler(self):
        code, r = antrag(FIX / "antrag-listenformat-fehler.md")
        text = befund_text(r)
        self.assertEqual(code, 1)
        self.assertIn("12 h, die Teilaufgaben ergeben 11 h", text)
        self.assertIn("Mehrere Gesamtsummen", text)
        self.assertIn("Feld „7. Anlagen“ ist leer", text)
        stufen = {f["befund"]: f["stufe"] for f in r["befunde"]}
        self.assertEqual(stufen["Feld „7. Anlagen“ ist leer."], "E", "leeres Feld steht nicht im L-CL-Katalog")
        self.assertTrue(all(s == "E" for b, s in stufen.items() if b.startswith("Mehrere Gesamtsummen")))
        for w in ["Mobile Geräte", "Kein Internet/WLAN", "Testdokumentation", "Mengengerüst"]:
            self.assertIn(w, text)
        self.assertEqual(r["gesamt_stunden"], 40)

    def test_puffer_stimmig(self):
        _, r = antrag(FIX / "antrag-listenformat-fehler.md")
        self.assertNotIn("passt nicht zu den Phasen", befund_text(r))

    def test_tabelle_summe(self):
        code, r = antrag(FIX / "schwacher-antrag.md")
        self.assertEqual(code, 1)
        self.assertTrue(any("ergeben 37 h" in f["befund"] for f in r["befunde"]))

    # --- berechtigte Anträge dürfen nichts Schwerwiegendes auslösen ---------------------
    def test_gute_antraege_ohne_befund(self):
        for f in [FIX / "antrag-gut-liste.md", FIX / "antrag-gut-nummeriert.md",
                  ROOT / "examples" / "beispiel-4-projektantrag-logging.md"]:
            for extra in ([], ["--strict"]):
                code, r = antrag(f, *extra)
                self.assertEqual(code, 0, f"{f.name} {extra}: {r['befunde']}")
                self.assertEqual(r["befunde"], [], f.name)

    def test_unter_rahmen_ist_kein_fehler(self):
        for f, h in [(FIX / "antrag-gut-liste.md", 38), (FIX / "antrag-gut-nummeriert.md", 38)]:
            _, r = antrag(f)
            self.assertEqual(r["gesamt_stunden"], h)
            self.assertFalse([b for b in r["befunde"] if b["kategorie"] == "rahmen"])

    def test_profil_und_rahmen_parameter(self):
        code, r = antrag(FIX / "antrag-gut-liste.md", "--max-stunden", "30")
        self.assertEqual(code, 1)
        self.assertIn("überschreitet den Rahmen von 30 h", befund_text(r))
        self.assertIn("IHK zu Leipzig", r["profil"])
        code, r = antrag(ROOT / "examples" / "beispiel-4-projektantrag-logging.md", "--max-stunden", "80")
        self.assertEqual(code, 0)
        txt = subprocess.run([sys.executable, str(ROOT / "scripts/check_antrag.py"), str(FIX / "antrag-gut-liste.md")],
                             capture_output=True, text=True).stdout
        self.assertIn("Profil: FISI, IHK zu Leipzig", txt)
        self.assertIn("NICHT „Antrag bestanden“", txt)

    # --- Exit-Code-Vertrag: je Befundkategorie --------------------------------------------
    def _variant(self, old, new, *extra):
        self.assertIn(old, GOOD)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.md"
            p.write_text(GOOD.replace(old, new), encoding="utf-8")
            return antrag(p, *extra)

    def test_exit_rechnen(self):
        for extra in ([], ["--strict"]):
            code, r = self._variant("Analyse – 6 Stunden", "Analyse – 7 Stunden", *extra)
            self.assertEqual(code, 1)
            self.assertTrue([f for f in r["befunde"] if f["kategorie"] == "rechnen" and f["stufe"] == "P-H"])

    def test_exit_rahmen_keine_stunden(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.md"
            p.write_text("# Antrag\n\nUmfangreiches Projekt ohne Stundenangaben mit Abgrenzung, Schnittstellen, Alternativen.\n", encoding="utf-8")
            code, r = antrag(p)
            self.assertEqual(code, 1)
            self.assertTrue([f for f in r["befunde"] if f["kategorie"] == "rahmen" and f["stufe"] == "P-A"])

    def test_exit_rahmen_ueberschritten(self):
        p = FIX / "antrag-zu-lang.md"
        p.write_text("# Antrag\n\nPhase A – 30 Stunden\n\n- Aufgabe (30 h)\n\nPhase B – 20 Stunden\n\n- Aufgabe (20 h)\n\nGesamt: 50 Stunden\n", encoding="utf-8")
        try:
            code, r = antrag(p)
            self.assertEqual(code, 1)
            self.assertTrue(any(f["stufe"] == "P-A" and "überschreitet" in f["befund"] for f in r["befunde"]))
        finally:
            p.unlink()

    def test_exit_inhalt_nur_strict(self):
        # Rechnung stimmt, Inhaltsthemen fehlen: P-H-Befunde der Kategorie inhalt
        mini = "# Antrag\n\nAnalyse – 10 Stunden\n\n- Aufgabe (10 h)\n\nGesamt: 10 Stunden\n"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.md"
            p.write_text(mini, encoding="utf-8")
            code, r = antrag(p)
            self.assertEqual(code, 0, "Inhaltsbefunde ändern den Exit-Code nur mit --strict")
            self.assertTrue([f for f in r["befunde"] if f["kategorie"] == "inhalt" and f["stufe"] == "P-H"])
            code, r = antrag(p, "--strict")
            self.assertEqual(code, 1)

    def test_exit_praesentation_nur_strict(self):
        old = "Eigener Laptop mit HDMI-Anschluss"
        code, r = self._variant(old, "Smartphone für die Vorführung, Eigener Laptop mit HDMI-Anschluss")
        self.assertEqual(code, 0)
        self.assertTrue([f for f in r["befunde"] if f["kategorie"] == "praesentation" and f["stufe"] == "P-H"])
        code, _ = self._variant(old, "Smartphone für die Vorführung, Eigener Laptop mit HDMI-Anschluss", "--strict")
        self.assertEqual(code, 1)

    def test_exit_text_nur_strict(self):
        old = "externes Kundenprojekt"
        code, r = self._variant(old, "externes externes Kundenprojekt")
        self.assertEqual(code, 0)
        self.assertTrue([f for f in r["befunde"] if f["kategorie"] == "text" and f["stufe"] == "P-H"])
        code, _ = self._variant(old, "externes externes Kundenprojekt", "--strict")
        self.assertEqual(code, 1)

    def test_exit_stufe_e_nie(self):
        # leeres Feld (E) und Zweifel/ODER (E): auch mit --strict kein Exit 1
        for extra in ([], ["--strict"]):
            code, r = self._variant("## 6. Anlagen", "## 6. Leeres Feld\n\n## 6b. Anlagen", *extra)
            self.assertEqual(code, 0)
            self.assertTrue([f for f in r["befunde"] if f["kategorie"] == "leeres_feld" and f["stufe"] == "E"])
            code, r = self._variant("externes Kundenprojekt", "externes Kundenprojekt (offen ODER intern?)", *extra)
            self.assertEqual(code, 0)
            self.assertTrue([f for f in r["befunde"] if f["stufe"] == "E" and f["kategorie"] == "text"])

    # --- Eingabeformate und Fehlerbehandlung (Exit 2) --------------------------------------
    def test_exit2_eingabefehler(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "bad.md").write_bytes(b"\xff\xfe\x00 kein utf8 \xff")
            (d / "x.xyz").write_text("Text", encoding="utf-8")
            (d / "kaputt.docx").write_bytes(b"das ist keine docx-Datei")
            (d / "kaputt.pdf").write_bytes(b"%PDF-1.4 abgeschnitten")
            for name, wort in [("fehlt.md", "nicht gefunden"), ("bad.md", "UTF-8"), ("x.xyz", "nicht unterstützt"),
                               ("kaputt.docx", "pandoc"), ("kaputt.pdf", "pdftotext")]:
                p = subprocess.run([sys.executable, str(ROOT / "scripts/check_antrag.py"), str(d / name)],
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 2, name)
                self.assertIn(wort, p.stderr, name)
                self.assertIn("nichts geprüft", p.stderr, name)
                q = subprocess.run([sys.executable, str(ROOT / "scripts/check_antrag.py"), str(d / name), "--json"],
                                   capture_output=True, text=True)
                self.assertEqual(q.returncode, 2)
                self.assertEqual(json.loads(q.stdout)["exit_code"], 2)

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc fehlt")
    def test_docx_eingabe(self):
        with tempfile.TemporaryDirectory() as d:
            docx = Path(d) / "b4.docx"
            subprocess.run(["pandoc", str(ROOT / "examples/beispiel-4-projektantrag-logging.md"), "-o", str(docx)], check=True)
            code, r = antrag(docx)
            self.assertEqual(code, 0)
            self.assertEqual(r["gesamt_stunden"], 40)
            self.assertTrue(r["quelle"]["konvertiert"])
            self.assertEqual(r["quelle"]["format"], "DOCX")
            self.assertTrue(any("Tabellen" in w for w in r["quelle"]["warnungen"]))
            fehler = Path(d) / "f.docx"
            subprocess.run(["pandoc", str(FIX / "antrag-listenformat-fehler.md"), "-o", str(fehler)], check=True)
            code, r = antrag(fehler)
            self.assertEqual(code, 1)

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_pdf_eingabe(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / "gut.pdf"
            r = export(FIX / "antrag-gut-liste.md", "pdf", pdf)
            if r.returncode != 0:
                self.skipTest("PDF-Erzeugung nicht möglich: " + r.stderr[:120])
            code, res = antrag(pdf)
            self.assertEqual(res["quelle"]["format"], "PDF")
            self.assertTrue(any("Fließtext" in w for w in res["quelle"]["warnungen"]))
            self.assertEqual(res["gesamt_stunden"], 38)
            self.assertEqual(code, 0, res["befunde"])


class CheckDocFormate(unittest.TestCase):
    """Eingabeformate und Exit-Code-Vertrag von check_doc.py."""

    def test_exit_vertrag(self):
        code, r = doc(FIX / "techfehler-doku.md")
        self.assertEqual(code, 0, "Befunde ändern den Exit-Code ohne --strict nicht")
        code, r = doc(FIX / "techfehler-doku.md", "--strict")
        self.assertEqual(code, 1, "Geheimnis im Klartext + --strict")
        code, r = doc(FIX / "gute-doku-formmaengel.md", "--strict")
        self.assertEqual(code, 1, "ein offener Platzhalter + --strict")
        code, r = doc(ROOT / "examples/beispiel-1-backup-pbs.md", "--strict")
        self.assertEqual(code, 0)

    def test_exit2(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "x.xyz").write_text("Text", encoding="utf-8")
            (d / "kaputt.pdf").write_bytes(b"%PDF-1.4 abgeschnitten")
            for name in ["fehlt.md", "x.xyz", "kaputt.pdf"]:
                p = subprocess.run([sys.executable, str(ROOT / "scripts/check_doc.py"), str(d / name)],
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 2, name)
                self.assertIn("nichts geprüft", p.stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc fehlt")
    def test_docx(self):
        with tempfile.TemporaryDirectory() as d:
            docx = Path(d) / "t.docx"
            subprocess.run(["pandoc", str(FIX / "techfehler-doku.md"), "-o", str(docx)], check=True)
            code, r = doc(docx)
            self.assertEqual(code, 0)
            self.assertTrue(r["quelle"]["konvertiert"])
            self.assertTrue(r["secrets"], "Klartext-Passwort auch nach DOCX-Konvertierung gefunden")

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / "t.pdf"
            r = export(FIX / "techfehler-doku.md", "pdf", pdf)
            if r.returncode != 0:
                self.skipTest("PDF-Erzeugung nicht möglich: " + r.stderr[:120])
            code, res = doc(pdf)
            self.assertEqual(code, 0)
            self.assertEqual(res["quelle"]["format"], "PDF")
            self.assertTrue(res["secrets"])


class Wirtschaftlichkeit(unittest.TestCase):
    def test_amort(self):
        self.assertIn("10.00 Monate", wirt("amort", "--investition", "3710", "--einsparung", "385", "--laufend", "14.02"))

    def test_keine_amortisation(self):
        self.assertIn("Keine monetäre Amortisation", wirt("amort", "--investition", "1000", "--einsparung", "10", "--laufend", "20"))

    def test_nwa(self):
        out = wirt("nwa", str(ROOT / "examples/beispiel1-nwa.csv"))
        self.assertIn("**8.40**", out)
        self.assertIn("**6.85**", out)

    def test_nwa_gewichte(self):
        p = FIX / "nwa-falsch.csv"
        p.write_text("Kriterium;Gewicht;A;B\nX;50;5;6\nY;40;7;3\n", encoding="utf-8")
        try:
            self.assertIn("WARNUNG", wirt("nwa", str(p)))
        finally:
            p.unlink()

    def test_kosten(self):
        self.assertIn("3.710,00 €", wirt("kosten", "--posten", "P:40h*15", "M:4h*55", "HW:2890"))


def antrag_text(text, *extra):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "a.md"
        f.write_text(text, encoding="utf-8")
        return antrag(f, *extra)


def wirt_roh(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts/wirtschaftlichkeit.py"), *args],
                          capture_output=True, text=True)


class AuditBefunde(unittest.TestCase):
    """Regressionen aus SKILL-AUDIT.md (02.12.2026), Maßnahmen P0-1 bis P0-6 und P1-6."""

    # --- check_antrag.py: keine Fehlalarme an eigenen Vorlagen (P0-5) --------------------
    def test_vorlage_antrag_ohne_fehlalarm(self):
        _, r = antrag(ROOT / "templates" / "ihk-projektantrag.md")
        kats = [f["kategorie"] for f in r["befunde"]]
        self.assertNotIn("praesentation", kats, befund_text(r))
        self.assertNotIn("leeres_feld", kats, befund_text(r))
        self.assertNotIn("Zweifel", befund_text(r))

    def test_verneinte_praesentationsmittel(self):
        kopf = "# Antrag\n\n## Zeitplan\nAnalyse – 10 Stunden\nGesamt: 10 Stunden\n\n## Präsentationsmittel\n"
        _, r = antrag_text(kopf + "Laptop, Beamer. Kein Smartphone, kein WLAN.\n")
        self.assertNotIn("praesentation", [f["kategorie"] for f in r["befunde"]], befund_text(r))
        _, r = antrag_text(kopf + "Laptop, Smartphone und WLAN.\n")
        self.assertEqual([f["kategorie"] for f in r["befunde"]].count("praesentation"), 2, befund_text(r))

    def test_verschachtelte_zeitplantabelle(self):
        tab = ("# Antrag\n\n| Phase | Tätigkeit | Stunden |\n|---|---|---|\n| **Analyse** | | **8** |\n"
               "| | Ist-Aufnahme | 5 |\n| | Anforderungen | 3 |\n| **Umsetzung** | | **20** |\n"
               "| | Installation | 20 |\n| **Summe** | | **28** |\n")
        _, r = antrag_text(tab)
        self.assertEqual(r["gesamt_stunden"], 28)
        self.assertFalse([f for f in r["befunde"] if f["kategorie"] == "rechnen"], befund_text(r))
        _, r = antrag_text(tab.replace("| Anforderungen | 3 |", "| Anforderungen | 2 |"))
        self.assertTrue(any("Analyse" in f["befund"] and f["kategorie"] == "rechnen" for f in r["befunde"]),
                        "Zwischensumme 8 h gegen Unterzeilen 7 h muss auffallen")

    def test_intern_extern_wortgrenze(self):
        _, r = antrag_text("# Antrag\n\nDie Internetanbindung wird erneuert.\n\nAnalyse – 10 Stunden\nGesamt: 10 Stunden\n")
        self.assertFalse(r["abdeckung"]["intern_extern"])
        _, r = antrag_text("# Antrag\n\nEs handelt sich um ein internes Projekt.\n\nAnalyse – 10 Stunden\nGesamt: 10 Stunden\n")
        self.assertTrue(r["abdeckung"]["intern_extern"])

    # --- Redteam 02.12.2026: Rückschritte aus Welle 1 (N1–N3) --------------------------
    PM_KOPF = "# Antrag\n\n## Zeitplan\nAnalyse – 10 Stunden\nGesamt: 10 Stunden\n\n## Präsentationsmittel\n"

    def _pm(self, satz):
        _, r = antrag_text(self.PM_KOPF + satz + "\n")
        return sorted(f["befund"][:6] for f in r["befunde"] if f["kategorie"] == "praesentation")

    def test_praesentationsmittel_verneinung_gegenfaelle(self):
        mobil, netz = "Mobile", "Kein I"
        faelle = {
            # verneint: kein Befund
            "Kein Smartphone, Handy oder Tablet.": [],
            "Laptop und Beamer, kein Smartphone, Tablet oder WLAN.": [],
            "Weder Smartphone noch Tablet.": [],
            "Smartphone nutzen wir nicht.": [],
            "Smartphone: nicht erlaubt. Laptop und Beamer.": [],
            "Kein Internet/WLAN und keine Smartphones einplanen; Demos vorab aufzeichnen.": [],
            "Laptop, Beamer, kein Internetzugang.": [],
            # nicht verneint: Befund
            "Laptop ohne Beamer und mit Smartphone.": [mobil],
            "Kein Beamer nötig, Smartphone als Hotspot.": [mobil],
            "Laptop, Beamer und Tablet für die Demo.": [mobil],
            "Internetzugang wird benötigt.": [netz],
            "Smartphone für die Demo, Beamer nicht nötig.": [mobil],
        }
        for satz, erwartet in faelle.items():
            self.assertEqual(self._pm(satz), erwartet, satz)

    def test_tabelle_phase_mit_erster_aufgabe_in_derselben_zeile(self):
        tab = ("# Antrag\n\n| Phase | Tätigkeit | Stunden |\n|---|---|---|\n| Analyse | Ist-Aufnahme | 5 |\n"
               "| | Anforderungen | 3 |\n| Umsetzung | Installation | 32 |\n| Summe | | 40 |\n")
        _, r = antrag_text(tab)
        self.assertEqual(r["gesamt_stunden"], 40)
        self.assertFalse([f for f in r["befunde"] if f["kategorie"] == "rechnen"], befund_text(r))
        code, r = antrag_text(tab.replace("| Summe | | 40 |", "| Summe | | 38 |"))
        self.assertTrue(any("ergeben 40 h" in f["befund"] for f in r["befunde"]), befund_text(r))
        self.assertEqual(code, 1)

    def test_zeitplantabelle_liefert_phasen_und_prueft_teilaufgaben_in_zellen(self):
        # Format des Hyper-V-Antrags: Teilaufgaben mit Stunden in Klammern in der Tätigkeitsspalte.
        tab = ("# Antrag\n\n| Phase | Tätigkeiten | Stunden |\n|---|---|---|\n"
               "| Analyse | Ist-Prozess aufnehmen (2 h), Anforderungen abstimmen (1 h), Mengengerüst (1 h) | 4 h |\n"
               "| Umsetzung | Basisumgebung (3 h), Automatisierung (5 h), Pilot-VM (0,5 h) | 8,5 h |\n"
               "| Test | Testfälle in unter 2 Stunden durchführen | 3 h |\n"
               "| Projektdokumentation | Textteil erstellen (5 h) | 5 h |\n"
               "| Puffer | Reserve (2 h) | 2 h |\n"
               "| **Gesamt** | | **22,5 h** |\n")
        code, r = antrag_text(tab)
        self.assertEqual(code, 0, befund_text(r))
        self.assertEqual([(p["text"], p["stunden"]) for p in r["phasen"]],
                         [("Analyse", 4), ("Umsetzung", 8.5), ("Test", 3), ("Projektdokumentation", 5), ("Puffer", 2)])
        self.assertEqual([p["teilaufgaben_summe"] for p in r["phasen"]], [4, 8.5, None, 5, 2],
                         "„unter 2 Stunden“ ohne Klammer ist keine Teilaufgabe")
        self.assertEqual(r["doku_stunden"], 5)
        code, r = antrag_text(tab.replace("Mengengerüst (1 h)", "Mengengerüst (2 h)"))
        self.assertEqual(code, 1)
        self.assertTrue(any("„Analyse“ nennt 4 h, die Teilaufgaben ergeben 5 h" in f["befund"]
                            for f in r["befunde"]), befund_text(r))

    def test_geheimnis_verweis_gegenfaelle(self):
        funde = ["Passwort: $Sommer2026!", "Kennwort: {Sommer2026!}", "Token: abcd1234efgh"]
        verweise = ["Passwort: ${DB_PASSWORD}", "Passwort: $DB_PASSWORD", "Passwort: {{ vault_db_pw }}",
                    "Passwort: $(pass show db)", "Passwort: <im Passwortmanager>", "Passwort: ********",
                    "Token: `[[OFFEN: Ablageort]]`"]
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.md"
            f.write_text("# 1 Test\n\n" + "\n\n".join(funde + verweise) + "\n", encoding="utf-8")
            _, r = doc(f)
            self.assertEqual([s["line"] for s in r["secrets"]], [3, 5, 7], r["secrets"])

    # --- check_antrag.py: keine stillen Falschwerte bei extrahiertem Text (P0-4) ---------
    def test_extrahierter_text_ohne_gesamtzeile_ist_nicht_belastbar(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check_antrag
        pdftext = ("Phase        Tätigkeiten                                   Stunden\n"
                   "Analyse      Abnahmekriterien mit dem Auftraggeber (1 h), Messung der\n"
                   "             Ausgangswerte einrichten und auswerten (2 h)        6\n"
                   "Umsetzung    Installation                                       34\n"
                   "Summe                                                           40\n")
        r = check_antrag.analyse(pdftext, 40.0)
        self.assertEqual(r["gesamt_stunden"], 40, "die Zeile „Summe 40“ ist eine Gesamtzeile, auch ohne Einheit")
        self.assertTrue(check_antrag.rechnung_belastbar(r, converted=True))
        ohne = check_antrag.analyse(pdftext.replace("Summe ", "      "), 40.0)
        self.assertFalse(check_antrag.rechnung_belastbar(ohne, converted=True))
        self.assertTrue(check_antrag.rechnung_belastbar(ohne, converted=False))
        gut = check_antrag.analyse(GOOD, 40.0)
        self.assertTrue(check_antrag.rechnung_belastbar(gut, converted=True))

    def test_pdf_rechenbefunde_sind_nur_hinweise(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check_antrag
        pdftext = ("Analyse – 10 Stunden\n- Ist-Aufnahme (4 h)\nUmsetzung – 20 Stunden\n"
                   "Puffer                Reserve für Fehler (2 h)\nGesamt: 20 Stunden\n")
        roh = check_antrag.analyse(pdftext, 40.0)["befunde"]
        self.assertEqual(check_antrag.exit_code(roh, False)[0], 1)
        ab = check_antrag.pdf_abwerten(roh)
        self.assertEqual(check_antrag.exit_code(ab, False)[0], 0)
        self.assertTrue(all(f["stufe"] == "E" and "am Original prüfen" in f["befund"]
                            for f in ab if f["kategorie"] == "rechnen"))
        zuviel = check_antrag.pdf_abwerten(check_antrag.analyse("Gesamt: 48 Stunden\n", 40.0)["befunde"])
        self.assertEqual(check_antrag.exit_code(zuviel, False)[0], 1, "Rahmenüberschreitung bleibt P-A")

    # --- wirtschaftlichkeit.py (P0-6) ----------------------------------------------------
    def test_kosten_tausenderpunkt(self):
        self.assertIn("1.890,00 €", wirt("kosten", "--posten", "HW:1.890"))
        self.assertIn("1.890,50 €", wirt("kosten", "--posten", "HW:1.890,50"))

    def test_nwa_prozentzeichen(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "n.csv"
            f.write_text("Kriterium;Gewicht;A;B\nRTO;60%;8;5\nKosten;40 %;4;9\n", encoding="utf-8")
            self.assertIn("**6.40**", wirt("nwa", str(f)))

    def test_nwa_fehler_enden_mit_exit2(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "n.csv"
            f.write_text("Kriterium;Gewicht;A;B\nRTO;60;8;5\nKosten;40;4\n", encoding="utf-8")
            for args in (["nwa", str(f)], ["nwa", str(Path(d) / "fehlt.csv")], ["kosten", "--posten", "HW:abc"]):
                p = wirt_roh(*args)
                self.assertEqual(p.returncode, 2, args)
                self.assertNotIn("Traceback", p.stderr, args)
                self.assertIn("nichts berechnet", p.stderr, args)

    def test_nwa_skala(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "n.csv"
            f.write_text("Kriterium;Gewicht;A;B\nRTO;60;80;5\nKosten;40;4;9\n", encoding="utf-8")
            self.assertIn("außerhalb der Skala", wirt("nwa", str(f)))
            self.assertNotIn("außerhalb der Skala", wirt("nwa", str(f), "--skala", "1-100"))

    # --- check_doc.py (P1-6) -------------------------------------------------------------
    def test_geheimnis_trotz_spitzer_klammer(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.md"
            f.write_text("# 1 Test\n\nDas Kennwort: Sommer2026! steht im <Tresor>.\n\n"
                         "Passwort: <im Passwortmanager>\n\nToken: `[[OFFEN: Ablageort]]`\n", encoding="utf-8")
            _, r = doc(f)
            self.assertEqual([s["line"] for s in r["secrets"]], [3], r["secrets"])

    def test_vorlage_doku_ohne_gliederungsbefund(self):
        _, r = doc(ROOT / "templates" / "ihk-projektdokumentation.md")
        self.assertEqual(r["heading_issues"], [])

    def test_min_pages(self):
        _, r = doc(FIX / "gute-doku-formmaengel.md", "--min-pages", "15")
        self.assertIn("length_warning", r)
        self.assertIn("unter", r["length_warning"])

    # --- export.sh (P0-1, P0-2, P2-6) ----------------------------------------------------
    def test_export_ohne_toten_mermaid_zweig(self):
        self.assertNotIn("--list-filters", (ROOT / "scripts" / "export.sh").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc fehlt")
    def test_export_nummeriert_nicht_doppelt(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "doku.md"
            shutil.copy(ROOT / "templates" / "ihk-projektdokumentation.md", src)
            subprocess.run(["bash", str(ROOT / "scripts/export.sh"), str(src), "html"], check=True, capture_output=True)
            html = (Path(d) / "doku.html").read_text(encoding="utf-8")
            self.assertNotIn("header-section-number", html)
            self.assertIn("1 Einleitung", html)

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc fehlt")
    def test_export_ueberschreibt_nicht(self):
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "x.md", Path(d) / "x.html"
            src.write_text("# 1 Titel\n\nText.\n", encoding="utf-8")
            out.write_text("ALT", encoding="utf-8")
            p = subprocess.run(["bash", str(ROOT / "scripts/export.sh"), str(src), "html"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(out.read_text(encoding="utf-8"), "ALT")
            import os
            subprocess.run(["bash", str(ROOT / "scripts/export.sh"), str(src), "html"], check=True,
                           capture_output=True, env={**os.environ, "FORCE": "1"})
            self.assertNotEqual(out.read_text(encoding="utf-8"), "ALT")


def doc_text(text, *extra):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "d.md"
        f.write_text(text, encoding="utf-8")
        return doc(f, *extra)


class RedteamSkripte(unittest.TestCase):
    """Befunde S1–S47 aus REDTEAM-BEFUNDE.md (02.12.2026), jeweils mit Gegenfall."""

    # --- check_doc.py: Geheimnisse (S1–S4, S7) -------------------------------------------
    def test_geheimnisse_in_ueblichen_schreibweisen(self):
        funde = ["MYSQL_ROOT_PASSWORD: Sommer2026!", "DB_PASSWORD=Sommer2026!", "**Passwort:** Sommer2026!",
                 "**Kennwort**: Sommer2026!", "Zugang: https://admin:Sommer2026!@host.example.org/",
                 "API_KEY_PROD = abcd1234efgh"]
        harmlos = ["Passwort: siehe Passwortmanager", "Passwort: mindestens 12 Zeichen", "Token: keiner",
                   "Secret: none", "Passwortrichtlinie: Länge vor Komplexität", "Passwortmanager: Eintrag „PBS“",
                   "Quelle: https://example.org/pfad:8443/seite", "DB_PASSWORD=${DB_PASSWORD}"]
        _, r = doc_text("# 1 Test\n\n" + "\n\n".join(funde + harmlos) + "\n")
        self.assertEqual([s["line"] for s in r["secrets"]], [3 + 2 * i for i in range(len(funde))], r["secrets"])

    def test_geheimnis_in_tabellenspalte(self):
        kopf = "# 1 Test\n\n| Benutzer | Passwort |\n|---|---|\n"
        code, r = doc_text(kopf + "| admin | Sommer2026! |\n| gast | <im Passwortmanager> |\n| x | siehe Tresor |\n", "--strict")
        self.assertEqual([s["line"] for s in r["secrets"]], [5], r["secrets"])
        self.assertEqual(code, 1)
        _, r = doc_text("# 1 Test\n\n| Zugang | Ablage Zugangsdaten |\n|---|---|\n| SSH | Passwortmanager, Eintrag PBS |\n")
        self.assertEqual(r["secrets"], [])

    # --- check_doc.py: Summenzeilen (S10–S15) --------------------------------------------
    def _summen(self, tabelle):
        return doc_text("# 1 K\n\n" + tabelle)[1]["sum_mismatches"]

    def test_summenzeilen_varianten(self):
        falsch = {
            "Gesamtkosten": "| Posten | Betrag |\n|---|---|\n| A | 100 € |\n| B | 200 € |\n| Gesamtkosten | 350 € |\n",
            "Std.": "| Phase | Dauer |\n|---|---|\n| A | 2 Std. |\n| B | 3 Std. |\n| Summe | 9 Std. |\n",
            "Sigma": "| Posten | h | Kosten |\n|---|---|---|\n| A | 4 | 100 € |\n| B | 6 | 100 € |\n| Σ | 10 | 250 € |\n",
            "Endsumme nach Zwischensumme": "| Phase | Stunden |\n|---|---|\n| A1 | 2 |\n| A2 | 3 |\n| Summe Analyse | 5 |\n| B1 | 10 |\n| B2 | 20 |\n| Summe | 99 |\n",
        }
        for name, tab in falsch.items():
            self.assertEqual(len(self._summen(tab)), 1, name)
        richtig = {
            "Zwischensumme": "| Posten | h |\n|---|---|\n| A | 2 |\n| B | 3 |\n| Zwischensumme Hardware | 5 |\n| C | 5 |\n| Summe | 10 |\n",
            "ca.": "| Phase | Stunden |\n|---|---|\n| A | 3 |\n| B | ca. 2 h |\n| C | 5 |\n| Summe | 10 |\n",
            "Gesamttest ist keine Summe": "| Phase | Stunden |\n|---|---|\n| Analyse | 3 |\n| Gesamttest | 4 |\n| Übergabe | 3 |\n| Summe | 10 |\n",
            "Nutzwert wird nicht summiert": "| Kriterium | Gewicht | A |\n|---|---|---|\n| X | 60 % | 8 |\n| Y | 40 % | 4 |\n| **Nutzwert** | 100 % | **6,40** |\n",
        }
        for name, tab in richtig.items():
            self.assertEqual(self._summen(tab), [], name)

    # --- check_doc.py: Absätze ohne prüfbaren Beleg (Stilprüfung) ------------------------
    def test_absatz_ohne_beleg(self):
        leer = ("Ceph ist ein verteiltes Speichersystem, das von der Virtualisierungsplattform direkt auf den Knoten "
                "verwaltet wird und über die grafische Oberfläche eingerichtet werden kann. Es bietet den Vorteil, dass "
                "alle Knoten auf denselben Speicherpool zugreifen und die Replikation der Daten vom System selbst "
                "übernommen wird, was die Verwaltung im Alltag für die Administratoren spürbar vereinfacht.")
        belegt = ("Ich habe Ceph auf den drei Knoten testweise eingerichtet und nach einem Neustart den Abgleich "
                  "beobachtet. Mit der vorhandenen Anbindung dauerte er 38 min, wie das Protokoll in Anlage A2 zeigt, "
                  "und damit länger als das vereinbarte Wartungsfenster, weshalb ich mich für die Replikation über "
                  "ZFS entschieden habe und Ceph für dieses Projekt nicht weiter verfolgt habe.")
        luecke = leer.replace("spürbar vereinfacht.", "spürbar vereinfacht. [[NACHWEIS: Messung]]")
        kurz = "Ceph ist ein verteiltes Speichersystem."
        _, r = doc_text("# 1 Umsetzung\n\n" + "\n\n".join([leer, belegt, luecke, kurz, "- " + leer]) + "\n")
        kandidaten = r["paragraphs_without_evidence"]
        self.assertEqual([k["line"] for k in kandidaten], [3], kandidaten)
        self.assertGreaterEqual(kandidaten[0]["words"], 40)
        self.assertEqual(r["exit_code"], 0, "Kandidaten sind Hinweise und ändern den Exit-Code nicht")

    # --- leere Eingabe (S16) -------------------------------------------------------------
    def test_leere_datei_ist_exit2(self):
        for inhalt in ("", "\n\n  \n"):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / "leer.md"
                f.write_text(inhalt, encoding="utf-8")
                for skript in ("check_doc.py", "check_antrag.py"):
                    p = subprocess.run([sys.executable, str(ROOT / "scripts" / skript), str(f), "--strict"],
                                       capture_output=True, text=True)
                    self.assertEqual(p.returncode, 2, skript)
                    self.assertIn("nichts geprüft", p.stderr, skript)

    # --- check_antrag.py: Gesamtzeilen (S17–S19) -----------------------------------------
    def test_gesamtzeile_ohne_einheit(self):
        code, r = antrag_text("# Antrag\n\n## Zeitplanung\nAnalyse – 8 Stunden\nUmsetzung – 30 Stunden\n\nGesamt: 45\n")
        self.assertEqual(r["gesamt_stunden"], 45)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["stufe"] == "P-A" and f["kategorie"] == "rahmen" for f in r["befunde"]), befund_text(r))

    def test_gesamtzeile_schreibweisen(self):
        for zeile in ("Total: 40 Stunden", "∑ 40 Stunden", "Σ 40 h", "Gesamtaufwand: 40 Stunden", "Insgesamt 40 h", "Summe: 40"):
            code, r = antrag_text(f"# Antrag\n\nAnalyse – 8 Stunden\nUmsetzung – 32 Stunden\n{zeile}\n")
            self.assertEqual((r["gesamt_stunden"], code), (40, 0), zeile + " " + befund_text(r))
            self.assertEqual(len(r["gesamtzeilen"]), 1, zeile)

    def test_gesamttest_ist_eine_phase(self):
        code, r = antrag_text("# Antrag\n\nAnalyse – 8 Stunden\nUmsetzung – 28 Stunden\nGesamttest und Abnahme – 4 Stunden\nGesamt: 40 Stunden\n")
        self.assertEqual((r["gesamt_stunden"], code, len(r["gesamtzeilen"])), (40, 0, 1), befund_text(r))

    # --- check_antrag.py: Listen (S20–S23, S25) ------------------------------------------
    def test_flache_stundenliste(self):
        liste = "- Analyse (8 h)\n- Planung (10 h)\n- Umsetzung (16 h)\n- Dokumentation (6 h)\n\nGesamt: 40 Stunden\n"
        code, r = antrag_text("# Antrag\n\n## Zeitplanung\n" + liste)
        self.assertEqual((code, len(r["phasen"])), (0, 4), befund_text(r))
        code, r = antrag_text("# Antrag\n\n## Zeitplanung\n" + liste.replace("(6 h)", "(5 h)"))
        self.assertEqual(code, 1, "39 h gegen Gesamt 40 muss auffallen")

    def test_phasen_als_ueberschriften(self):
        text = ("# Antrag\n\n### Phase 1: Analyse\n- Ist-Aufnahme (3 h)\n- Soll-Konzept (5 h)\n\n"
                "### Phase 2: Umsetzung\n- Installation (32 h)\n\nGesamt: 40 Stunden\n")
        code, r = antrag_text(text)
        self.assertEqual(code, 0, befund_text(r))

    def test_verschachtelte_liste_zaehlt_nicht_doppelt(self):
        text = ("# Antrag\n\nAnalyse – 8 Stunden\n- Ist-Aufnahme (4 h)\n  - Interviews (2 h)\n  - Inventar (2 h)\n"
                "- Anforderungen (4 h)\nUmsetzung – 32 Stunden\nGesamt: 40 Stunden\n")
        code, r = antrag_text(text)
        self.assertEqual(code, 0, befund_text(r))

    def test_phase_mit_klammerzusatz_und_kommentar(self):
        text = ("# Antrag\n\n<!-- Analyse – 9 Stunden (alter Stand) -->\nAnalyse – 8 Stunden (Ist-Analyse, Soll-Konzept)\n"
                "Umsetzung – 32 Stunden\nGesamt: 40 Stunden\n")
        code, r = antrag_text(text)
        self.assertEqual((code, [p["stunden"] for p in r["phasen"]]), (0, [8, 32]), befund_text(r))

    def test_feld_nur_mit_kommentar_ist_leer(self):
        _, r = antrag_text("# Antrag\n\n## Projektumfeld\n<!-- hier eintragen -->\n\n## Ziel\n---\n\n## Zeit\nGesamt: 40 Stunden\n")
        self.assertEqual(sorted(f["befund"] for f in r["befunde"] if f["kategorie"] == "leeres_feld"),
                         ["Feld „Projektumfeld“ ist leer.", "Feld „Ziel“ ist leer."])

    # --- check_antrag.py: Tabellen (S27–S29) ---------------------------------------------
    def test_tabellen_spaltenwahl(self):
        faelle = {
            "Nr-Spalte": "| Nr | Phase | Stunden |\n|---|---|---|\n| 1 | Analyse | 8 |\n| 2 | Umsetzung | 32 |\n| | Summe | 40 |\n",
            "Total": "| Phase | Stunden |\n|---|---|\n| Analyse | 8 |\n| Umsetzung | 32 |\n| Total | 40 |\n",
            "Dauer (h)": "| Phase | Dauer (h) |\n|---|---|\n| Analyse | 8 |\n| Umsetzung | 32 |\n| Summe | 40 |\n",
            "Stundensatz daneben": "| Posten | Stundensatz | Stunden | Kosten |\n|---|---|---|---|\n| Analyse | 15 | 8 | 120 |\n"
                                   "| Umsetzung | 15 | 32 | 480 |\n| Summe | | 40 | 600 |\n",
        }
        for name, tab in faelle.items():
            code, r = antrag_text("# Antrag\n\n" + tab)
            self.assertEqual((r["gesamt_stunden"], code), (40, 0), name + ": " + befund_text(r))

    # --- check_antrag.py: Exit 2 über die Kommandozeile ----------------------------------
    @unittest.skipUnless(shutil.which("pandoc"), "pandoc fehlt")
    def test_konvertiert_ohne_gesamtzeile_exit2(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.html"
            f.write_text("<h1>Antrag</h1><p>Analyse – 8 Stunden</p><p>Umsetzung – 30 Stunden</p>", encoding="utf-8")
            p = subprocess.run([sys.executable, str(ROOT / "scripts/check_antrag.py"), str(f), "--json"],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(json.loads(p.stdout)["exit_code"], 2)

    # --- wirtschaftlichkeit.py (S38, S40, S41) -------------------------------------------
    def test_nwa_kodierung_und_sonderwerte(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "n.csv"
            f.write_bytes("Kriterium;Gewicht;A;B\nVerfügbarkeit;60;8;5\nKosten;40;4;9\n".encode("cp1252"))
            self.assertIn("**6.40**", wirt("nwa", str(f)), "Excel-CSV in Windows-Kodierung muss lesbar sein")
            f.write_text("Kriterium;Gewicht;A;B\nX;60;nan;5\nY;40;4;9\n", encoding="utf-8")
            p = wirt_roh("nwa", str(f))
            self.assertEqual(p.returncode, 2)
            self.assertNotIn("Traceback", p.stderr)
            f.write_text("Kriterium;Gewicht;A;B\nX;50;8;4\nY;50;4;8\n", encoding="utf-8")
            self.assertIn("Gleichstand", wirt("nwa", str(f)))
        self.assertEqual(wirt_roh("kosten", "--posten", "HW:inf").returncode, 2)

    # --- export.sh, dist.sh (S44, S45, S47) ----------------------------------------------
    @unittest.skipUnless(shutil.which("pandoc"), "pandoc fehlt")
    def test_export_schalter_und_quelle(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "x.md", Path(d) / "x.html"
            src.write_text("# Titel\n\nText.\n", encoding="utf-8")
            out.write_text("ALT", encoding="utf-8")
            sh = ["bash", str(ROOT / "scripts/export.sh")]
            p = subprocess.run(sh + [str(src), "html"], capture_output=True, text=True, env={**os.environ, "FORCE": "0"})
            self.assertEqual((p.returncode, out.read_text(encoding="utf-8")), (2, "ALT"), "FORCE=0 ist nicht gesetzt")
            subprocess.run(sh + [str(src), "html"], check=True, capture_output=True,
                           env={**os.environ, "FORCE": "1", "NUMBER_SECTIONS": "0"})
            html = out.read_text(encoding="utf-8")
            self.assertIn("<h1", html)
            self.assertNotIn("header-section-number", html, "NUMBER_SECTIONS=0 ist nicht gesetzt")
            subprocess.run(sh + [str(src), "html"], check=True, capture_output=True,
                           env={**os.environ, "FORCE": "1", "NUMBER_SECTIONS": "1"})
            self.assertIn("header-section-number", out.read_text(encoding="utf-8"))
            vorher = src.read_text(encoding="utf-8")
            p = subprocess.run(sh + [str(src), "html", str(src)], capture_output=True, text=True,
                               env={**os.environ, "FORCE": "1"})
            self.assertEqual((p.returncode, src.read_text(encoding="utf-8")), (2, vorher), "Quelle darf nie Ziel sein")

    @unittest.skipUnless(shutil.which("zip"), "zip fehlt")
    def test_dist_paket(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run(["bash", str(ROOT / "scripts/dist.sh"), "rel.zip"], cwd=d, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            ziel = Path(d) / "rel.zip"
            self.assertTrue(ziel.is_file(), "relatives Ziel gehört ins Aufrufverzeichnis")
            namen = subprocess.run(["unzip", "-Z1", str(ziel)], capture_output=True, text=True).stdout
            self.assertIn("abschlussarbeit/SKILL.md", namen)
            for verboten in ("/.git/", "tests/runs/", "__pycache__", ".DS_Store"):
                self.assertNotIn(verboten, namen)
            p = subprocess.run(["bash", str(ROOT / "scripts/dist.sh"), "rel.zip"], cwd=d, capture_output=True, text=True,
                               env={**os.environ, "FORCE": "0"})
            self.assertEqual(p.returncode, 2, "FORCE=0 ersetzt nicht")


class Referenzen(unittest.TestCase):
    """Welle 2: Die Referenzen widersprechen sich nicht und folgen den Merkblättern (Abruf 02.12.2026)."""

    REF = ROOT / "references"

    def lies(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def zeile(self, rel, anfang):
        treffer = [l for l in self.lies(rel).splitlines() if l.startswith(anfang)]
        self.assertEqual(len(treffer), 1, f"{rel}: genau eine Zeile mit {anfang!r} erwartet")
        return treffer[0]

    def test_zahlen_nur_in_ihk_anforderungen(self):
        # 40 h (VO § 20) sind bewusst ausgenommen: Sie stehen als Rahmen in Katalog und Beispielen.
        muster = {
            "Seitenumfang": r"\b(10|15|20|25) Seiten\b|\b15 ?(–|-|bis) ?(max\. )?25\b|12 dichte",
            "Dateigröße": r"(?<![\d,])4 ?MB\b(?!/s)",
            "Präsentationsdauer": r"\b13 ?(–|-|bis) ?15\b|\b15 ?min",
            "Fristen": r"\b(01\.0[39]|31\.03|30\.09|15\.05|15\.11)\.",
            "Zulassungshürde": r"\b30 Punkte",
        }
        import re
        funde = []
        dateien = ([d for d in sorted(self.REF.glob("*.md")) if d.name != "ihk-anforderungen.md"]
                   + sorted((ROOT / "modes").glob("*.md")) + [ROOT / "SKILL.md"])
        for d in dateien:
            for nr, z in enumerate(d.read_text(encoding="utf-8").splitlines(), 1):
                for name, m in muster.items():
                    if re.search(m, z):
                        funde.append(f"{d.name}:{nr} {name}: {z[:80]}")
        self.assertEqual(funde, [], "IHK-Zahlen gehören nur nach ihk-anforderungen.md")

    def test_deckblatt_nennt_praktikumsbetrieb(self):
        z = self.zeile("references/ihk-anforderungen.md", "| Deckblatt |")
        for angabe in ("Projektthema", "Name und Vorname", "Prüflingsnummer", "Ausbildungsberuf",
                       "Ausbildungsbetrieb und Praktikumsbetrieb", "Projektzeitraum"):
            self.assertIn(angabe, z)
        vorlage = self.lies("templates/ihk-projektdokumentation.md")
        kopf = vorlage.split("---")[1]
        for feld in ("title:", "author:", "pruefnummer:", "beruf:", "ausbildungsbetrieb:", "praktikumsbetrieb:", "projektzeitraum:"):
            self.assertIn(feld, kopf)

    def test_umschulung_praktikumsbetrieb_nicht_mehr_nv(self):
        t = self.lies("references/ihk-anforderungen.md")
        abschnitt = t.split("## 8a. Umschulung")[1].split("## 9.")[0]
        self.assertNotIn("Ob Praktikumsbetrieb oder Bildungsträger", abschnitt)
        self.assertIn("Umschüler tragen den Praktikumsbetrieb ein", abschnitt)

    def test_anlagenregeln_und_meilensteine(self):
        z = self.zeile("references/ihk-anforderungen.md", "| Anlagen |")
        for teil in ("Anlagenverzeichnis", "fortlaufend nummeriert", "auf jede Anlage verwiesen"):
            self.assertIn(teil, z)
        self.assertTrue(z.rstrip().endswith("| V |"), "„darf maximal“ ist V, nicht V (soll)")
        self.assertIn("Meilensteinen", self.zeile("references/ihk-anforderungen.md", "| Textteil: Inhalt |"))
        vorlage = self.lies("templates/ihk-projektdokumentation.md")
        self.assertIn("## Anlagenverzeichnis", vorlage)
        self.assertIn("Meilensteine", vorlage)
        self.assertIn("Anlagenverzeichnis", self.lies("references/checklisten.md"))

    def test_status_soll_stellen(self):
        t = self.lies("references/ihk-anforderungen.md")
        self.assertIn("| V; Umfang V (soll) |", self.zeile("references/ihk-anforderungen.md", "| Kunden- und Administratordokumentation |"))
        self.assertIn("V (soll)", self.zeile("references/ihk-anforderungen.md", "| Dauer |"))
        self.assertNotIn("Präsentation max. 15 min", t)
        self.assertIn("gilt als nicht erbracht (L-149)", t)
        self.assertIn("0 Punkten bewertet (L-111)", t)

    def test_nachweisziele_und_stand(self):
        t = self.lies("references/ihk-anforderungen.md")
        z = self.zeile("references/ihk-anforderungen.md", "| Nachweisziele |")
        for nr in range(1, 7):
            self.assertIn(f"({nr})", z)
        self.assertIn("Schwachstellen", z)
        self.assertIn("Recherchestand: 02.12.2026", t)
        self.assertNotIn("http", t, "URLs stehen in research/quellen.md")
        q = self.lies("research/quellen.md")
        self.assertIn("mb-04-149", q)
        self.assertIn("FAQ Hilfsmittel in der Prüfung", q)

    def test_widerspruchsstellen_behoben(self):
        c = self.lies("references/checklisten.md")
        self.assertNotIn("Kennzeichnung ergänzt", c)
        self.assertIn("[V] Inhaltsverzeichnis auf gesondertem Blatt", c)
        self.assertNotIn("(Anhang)", c)
        self.assertNotIn("Anhang (Kundendoku", self.lies("references/dokumentarten.md"))
        q = self.lies("references/qualitaetspruefung.md")
        self.assertEqual(q.count("Projektantrag"), 1, "Projektantrag nur noch im Geltungsbereich")
        a = self.lies("references/antragspruefung-leipzig.md")
        self.assertNotIn("wird nicht mehr abgelehnt", a)
        zeilen = a.splitlines()
        i = [n for n, l in enumerate(zeilen) if l[:3] in ("1. ", "2. ", "3. ", "4. ", "5. ") and "**" in l[:6]]
        letzte5 = i[-5:]
        self.assertEqual(letzte5, list(range(letzte5[0], letzte5[0] + 5)), "Ausgabeformat 1–5 zusammenhängend")
        self.assertGreater(next(n for n, l in enumerate(zeilen) if l.startswith("**Profil:**")), letzte5[-1])
        self.assertIn("V, V (soll) oder P", self.lies("modes/ihk.md"))
        self.assertIn("Ist das Dokument ein Projektantrag", self.lies("modes/redteam.md"))

    def test_export_md_verspricht_nichts_falsches(self):
        e = self.lies("references/export.md")
        self.assertNotIn("passend zu den Layoutvorgaben", e)
        self.assertNotIn("--lof", e)
        for alt in ("LuaLaTeX", "LINESTRETCH", "TEXBIN", "pdfunite"):
            self.assertNotIn(alt, e, "LaTeX-Weg ist entfallen")
        self.assertIn("check_pdf.py", e)
        skript = self.lies("scripts/export.sh")
        import re
        for var in set(re.findall(r"`([A-Z_]{3,})(?:=[^`]*)?`", e)):
            self.assertIn(var, skript, f"export.md nennt {var}, das Skript kennt es nicht")


def seitentext(pdf, seite):
    return subprocess.run(["pdftotext", "-layout", "-f", str(seite), "-l", str(seite), str(pdf), "-"],
                          capture_output=True, text=True).stdout


def seiten(pdf):
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    return int(re.search(r"^Pages:\s+(\d+)", out, re.M).group(1))


def check_pdf(pdf, *extra):
    p = subprocess.run([sys.executable, str(ROOT / "scripts/check_pdf.py"), str(pdf), "--json", *extra],
                       capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else {}), p


def kategorien(r):
    return {b["kategorie"] for b in r["befunde"]}


class TypstExport(unittest.TestCase):
    """export.sh (PDF über Typst) und check_pdf.py. Die Doku-Vorlage wird einmal exportiert
    und von den Tests zu Deckblatt, Schrift, Seitenzählung und Wortbestand geteilt."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        cls.md = d / "doku.md"
        cls.pdf = d / "doku.pdf"
        cls.r = None
        if PDF_WERKZEUGE:
            shutil.copy(ROOT / "templates/ihk-projektdokumentation.md", cls.md)
            cls.r = export(cls.md, "pdf", cls.pdf, TOC=None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_deckblatt_und_verzeichnis(self):
        self.assertEqual(self.r.returncode, 0, self.r.stderr)
        pdf = self.pdf
        s1, s2, s3 = (seitentext(pdf, n) for n in (1, 2, 3))
        for w in ["Projektthema", "Name, Vorname", "Prüflingsnummer", "Ausbildungsberuf",
                  "Ausbildungsbetrieb", "Praktikumsbetrieb", "Projektzeitraum"]:
            self.assertIn(w, s1)
        self.assertNotIn("Inhaltsverzeichnis", s1)
        self.assertIn("Inhaltsverzeichnis", s2)
        # Kapitel 1 beginnt auf einer neuen Seite nach dem Verzeichnis (das Verzeichnis der
        # Vorlage braucht zwei Seiten; wie viele es sind, ist nicht Gegenstand des Tests).
        _, r, _ = check_pdf(pdf, "--quelle", str(self.md))
        ab = r["textteil"]["ab"]
        self.assertGreaterEqual(ab, 3)
        kapitelseite = seitentext(pdf, ab)
        self.assertIn("1.1 Projektumfeld", kapitelseite)
        self.assertNotIn(". . .", kapitelseite, "auf der Kapitelseite steht kein Verzeichniseintrag mehr")
        self.assertNotIn("1 Einleitung\n", "".join(z.strip() + "\n" for z in s2.splitlines() if ". ." not in z and "· ·" not in z),
                         "Kapitel 1 steht nicht auf der Verzeichnisseite")
        del s3
        gesamt = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True).stdout
        self.assertNotIn("1 1 Einleitung", gesamt)

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_schrift_eingebettet_und_a4(self):
        code, r, p = check_pdf(self.pdf)
        self.assertTrue(r["a4"])
        self.assertIn("Carlito", " ".join(r["schriften"]))
        self.assertFalse(kategorien(r) & {"schrift", "format"}, r["befunde"])

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_eigene_seitenzaehlung(self):
        code, r, p = check_pdf(self.pdf)
        self.assertEqual(len(r["teile"]), 3)
        for teil in r["teile"][1:]:
            self.assertIn("Seite 1 von", seitentext(self.pdf, teil["ab"]))
        self.assertNotIn("zaehlung", kategorien(r), r["befunde"])

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_wortbestand(self):
        code, r, p = check_pdf(self.pdf, "--quelle", str(self.md))
        self.assertEqual(r["woerter_fehlen"], {})
        mit = Path(self.tmp.name) / "mit-zusatz.md"
        text = self.md.read_text(encoding="utf-8")
        mit.write_text(text + "\n\nZusatzprüfwort steht hier im Fließtext.\n", encoding="utf-8")
        code, r, p = check_pdf(self.pdf, "--quelle", str(mit))
        self.assertIn("wortbestand", kategorien(r))
        self.assertIn("zusatzprüfwort", " ".join(r["woerter_fehlen"]).lower())
        self.assertEqual(code, 0)
        code, r, p = check_pdf(self.pdf, "--quelle", str(mit), "--strict")
        self.assertEqual(code, 1)


    def test_ohne_typst_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "a.md"
            md.write_text("# Titel\n\nText.\n", encoding="utf-8")
            pdf = Path(d) / "a.pdf"
            r = export(md, "pdf", pdf, TYPST="/nicht/vorhanden/typst")
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("TYPST", r.stderr)
            self.assertFalse(pdf.exists())

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_zeilenvorschub(self):
        satz = "Der Server sichert die Daten jede Nacht auf ein getrenntes System und prüft danach die Sicherung. "
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "z.md"
            md.write_text("---\ntitle: Zeilenprobe\n---\n\n" + satz * 10 + "\n", encoding="utf-8")
            pdf = Path(d) / "z.pdf"
            r = export(md, "pdf", pdf)
            self.assertEqual(r.returncode, 0, r.stderr)
            html = subprocess.run(["pdftotext", "-bbox-layout", str(pdf), "-"],
                                  capture_output=True, text=True).stdout
            ys = [float(m) for m in re.findall(r'<line [^>]*yMin="([0-9.]+)"', html)]
            abstaende = collections.Counter(round(b - a, 2) for a, b in zip(ys, ys[1:]) if b > a)
            haeufigster = abstaende.most_common(1)[0][0]
            self.assertAlmostEqual(haeufigster, 20.14, delta=0.25, msg=str(abstaende.most_common(5)))

    @unittest.skipUnless(PDF_WERKZEUGE and shutil.which("pdfinfo"), PDF_SKIP + " (oder pdfinfo)")
    def test_antrag_einbinden(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            antrag_md = d / "antrag.md"
            shutil.copy(FIX / "antrag-gut-liste.md", antrag_md)
            antrag_pdf = d / "antrag.pdf"
            r = export(antrag_md, "pdf", antrag_pdf)
            self.assertEqual(r.returncode, 0, r.stderr)
            n = seiten(antrag_pdf)
            md = d / "doku.md"
            shutil.copy(ROOT / "templates/ihk-projektdokumentation.md", md)
            ohne, mit = d / "ohne.pdf", d / "mit.pdf"
            self.assertEqual(export(md, "pdf", ohne).returncode, 0)
            r = export(md, "pdf", mit, ANTRAG_PDF=str(antrag_pdf))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(seiten(mit), seiten(ohne) + n)
            fehl = d / "fehl.pdf"
            r = export(md, "pdf", fehl, ANTRAG_PDF="/gibt/es/nicht.pdf")
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertFalse(fehl.exists())

    @unittest.skipUnless(PDF_WERKZEUGE and shutil.which("pdfinfo"), PDF_SKIP + " (oder pdfinfo)")
    def test_einbinden_pfad_mit_sonderzeichen(self):
        # Pandoc maskiert Metadaten für Typst (_ wird \_); der Pfad muss unverändert ankommen.
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d) / "abgabe_2026 #1 [neu]"
            ordner.mkdir()
            antrag_md = ordner / "antrag.md"
            shutil.copy(FIX / "antrag-gut-liste.md", antrag_md)
            antrag_pdf = ordner / "antrag_final*$x@y.pdf"
            r = export(antrag_md, "pdf", antrag_pdf)
            self.assertEqual(r.returncode, 0, r.stderr)
            md = ordner / "doku.md"
            md.write_text("---\ntitle: Probe\n---\n\n# Einleitung\n\nText.\n", encoding="utf-8")
            eins, zwei = ordner / "eins.pdf", ordner / "zwei.pdf"
            r = export(md, "pdf", eins, ANTRAG_PDF=str(antrag_pdf))
            self.assertEqual(r.returncode, 0, r.stderr)
            r = export(md, "pdf", zwei, ANTRAG_PDF=str(antrag_pdf), NACHWEIS_PDF=str(antrag_pdf))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(seiten(zwei), seiten(eins) + seiten(antrag_pdf))

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_mermaid_mit_und_ohne_mmdc(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            md = d / "m.md"
            md.write_text("# Diagramm\n\nVorher.\n\n```mermaid\nflowchart LR\n  A --> B\n```\n\nNachher.\n",
                          encoding="utf-8")
            stub = d / "mmdc-stub"
            stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do\n  if [ "$1" = "-o" ]; then out="$2"; fi\n  shift\ndone\n'
                            'printf \'%s\' \'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80" '
                            'viewBox="0 0 200 80"><rect width="200" height="80" fill="white" stroke="black"/></svg>\' '
                            '> "$out"\n', encoding="utf-8")
            stub.chmod(0o755)
            mit = d / "mit.pdf"
            r = export(md, "pdf", mit, MMDC=str(stub))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("bleiben als Code", r.stderr)
            text = subprocess.run(["pdftotext", str(mit), "-"], capture_output=True, text=True).stdout
            self.assertNotIn("flowchart", text)
            # ohne mmdc: PATH nur aus Verweisen auf die nötigen Werkzeuge
            bin_ = d / "bin"
            bin_.mkdir()
            for name in ["pandoc", "pdfinfo", "awk", "grep", "mktemp", "dirname", "basename", "rm", "cat", "sed",
                         "tr", "cp", "mv", "ls", "head", "tail", "wc", "sort", "date", "bash", "sh", "env", "cut",
                         "uname", "mkdir", "printf", "pwd"]:
                pfad = shutil.which(name)
                if pfad and not (bin_ / name).exists():
                    (bin_ / name).symlink_to(pfad)
            ohne = d / "ohne.pdf"
            r = export(md, "pdf", ohne, MMDC=None, PATH=str(bin_))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("mmdc fehlt", r.stderr)
            text = subprocess.run(["pdftotext", str(ohne), "-"], capture_output=True, text=True).stdout
            self.assertIn("flowchart", text)

    @unittest.skipUnless(PDF_WERKZEUGE, PDF_SKIP)
    def test_check_pdf_exit_2_und_groesse(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            p = subprocess.run([sys.executable, str(ROOT / "scripts/check_pdf.py"), "/gibt/es/nicht.pdf"],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            text = d / "text.pdf"
            text.write_text("Das ist keine PDF.\n", encoding="utf-8")
            p = subprocess.run([sys.executable, str(ROOT / "scripts/check_pdf.py"), str(text)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            md = d / "a.md"
            shutil.copy(FIX / "antrag-gut-liste.md", md)
            pdf = d / "a.pdf"
            self.assertEqual(export(md, "pdf", pdf).returncode, 0)
            code, r, p = check_pdf(pdf, "--max-mb", "0.0001", "--strict")
            self.assertEqual(code, 1)
            self.assertIn("groesse", kategorien(r))

    def test_vorhandene_ausgabe_bleibt(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "a.md"
            md.write_text("# Titel\n\nText.\n", encoding="utf-8")
            pdf = Path(d) / "a.pdf"
            pdf.write_bytes(b"alt")
            r = export(md, "pdf", pdf, FORCE=None)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertEqual(pdf.read_bytes(), b"alt")


class Struktur(unittest.TestCase):
    """Welle 5: Modusdateien, SKILL.md, erzeugte Commands und Größenbudgets."""

    MODI = sorted(ROOT.glob("modes/*.md"))
    KOPF = ("Zweck:", "Eingabe:", "Ohne Eingabe:", "Lade:")
    ENDUNGEN = (".md", ".py", ".sh", ".typ", ".csv")
    # Dateien des Nutzers, keine Skill-Dateien (Name ohne Ordner)
    NUTZERDATEIEN = {"projektakte.md", "dokument.md", "doku.md", "datei.md"}
    # Weitere Ausnahmen, je mit Grund.
    AUSNAHMEN = set()
    # dokumentarten.md nennt Vorlagen ohne Ordner (Spalte „Vorlage“); sie liegen in templates/ (sonst gilt references/).
    VORLAGEN_OHNE_ORDNER = {"dokumentarten.md"}

    def lies(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def verweise(self, text):
        """Dateinamen in Backticks (auch innerhalb von Befehlen) mit passender Endung."""
        out = []
        for span in re.findall(r"`([^`\n]+)`", text):
            for tok in re.findall(r"[^\s|\[\]()\"„“,;]+", span):
                tok = tok.rstrip(".:")
                if tok.endswith(self.ENDUNGEN) and not tok.startswith("."):  # „.md“ allein nennt nur eine Endung
                    out.append(tok)
        return out

    def fehlende(self, datei):
        fehlt = []
        for tok in self.verweise(datei.read_text(encoding="utf-8")):
            if any(c in tok for c in "<>*") or tok in self.AUSNAHMEN:
                continue
            if "/" in tok:
                ziel = ROOT / tok
            elif tok in self.NUTZERDATEIEN:
                continue
            elif tok.endswith((".py", ".sh")):
                ziel = ROOT / "scripts" / tok
            elif datei.name in self.VORLAGEN_OHNE_ORDNER and (ROOT / "templates" / tok).is_file():
                ziel = ROOT / "templates" / tok
            else:
                ziel = ROOT / "references" / tok
            if not ziel.is_file():
                fehlt.append(f"{datei.relative_to(ROOT)}: {tok}")
        return fehlt

    def test_modusdateien_haben_kopf(self):
        self.assertEqual(len(self.MODI), 12)
        for d in self.MODI:
            zeilen = d.read_text(encoding="utf-8").splitlines()
            self.assertEqual(zeilen[0], f"# /fisi-{d.stem}", d.name)
            schritt = next((n for n, z in enumerate(zeilen) if re.match(r"\d+\. ", z)), len(zeilen))
            for k in self.KOPF:
                n = sum(1 for z in zeilen[:schritt] if z.startswith(k))
                self.assertEqual(n, 1, f"{d.name}: genau eine Zeile {k!r} vor dem ersten Schritt, gefunden {n}")

    def test_genannte_dateien_existieren(self):
        fehlt = []
        for d in self.MODI + [ROOT / "SKILL.md"] + sorted((ROOT / "references").glob("*.md")):
            fehlt += self.fehlende(d)
        self.assertEqual(fehlt, [], "Verweise auf nicht vorhandene Dateien")

    def test_skill_md_kennt_jeden_modus(self):
        skill = self.lies("SKILL.md")
        namen = {d.stem for d in self.MODI}
        tabelle = set(re.findall(r"^\| `/fisi-([\w-]+)` \|", skill, re.M))
        self.assertEqual(tabelle, namen, "Modus-Tabelle in SKILL.md und modes/ stimmen nicht überein")
        self.assertNotIn("Zusätzlich laden", skill)
        self.assertNotIn("modi.md", skill)
        desc = re.search(r"^description: (.*)$", skill, re.M).group(1)
        for n in sorted(namen):
            self.assertRegex(desc, rf"(?<![\w-])(/fisi)?-{n}(?![\w-])", f"description nennt {n} nicht")

    def test_skill_md_umfang(self):
        pfad = ROOT / "SKILL.md"
        self.assertLessEqual(len(pfad.read_text(encoding="utf-8").splitlines()), 95)
        self.assertLessEqual(pfad.stat().st_size, 12250)

    def test_commands_entsprechen_der_erzeugung(self):
        skript = ROOT / "scripts" / "gen_commands.py"

        def lauf(wurzel):
            return subprocess.run([sys.executable, str(wurzel / "scripts" / "gen_commands.py"), "--check"],
                                  capture_output=True, text=True)

        p = lauf(ROOT)
        self.assertEqual(p.returncode, 0, p.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            kopie = Path(tmp) / "skill"
            shutil.copytree(ROOT / "modes", kopie / "modes")
            shutil.copytree(ROOT / "commands", kopie / "commands")
            (kopie / "scripts").mkdir()
            shutil.copy(skript, kopie / "scripts" / "gen_commands.py")
            self.assertEqual(lauf(kopie).returncode, 0)
            cmd = kopie / "commands" / "fisi-check.md"
            cmd.write_text(cmd.read_text(encoding="utf-8") + "\nVon Hand ergänzt\n", encoding="utf-8")
            p = lauf(kopie)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertIn("fisi-check.md", p.stderr)
            shutil.copy(ROOT / "commands" / "fisi-check.md", cmd)
            modus = kopie / "modes" / "check.md"
            modus.write_text("\n".join(z for z in modus.read_text(encoding="utf-8").splitlines()
                                       if not z.startswith("Lade:")) + "\n", encoding="utf-8")
            p = lauf(kopie)
            self.assertEqual(p.returncode, 2, p.stderr)

    def test_antragslauf_groesse(self):
        teile = ["SKILL.md", "modes/ihk.md", "references/ihk-anforderungen.md", "references/checklisten.md",
                 "references/antragspruefung-leipzig.md"]
        groessen = {t: (ROOT / t).stat().st_size for t in teile}
        summe = sum(groessen.values())
        # Planziel waren 14.000 Tokens (49.000 Bytes); erreicht sind rund 15.400 (vorher 17.600).
        # Die Grenze hier hält den erreichten Stand fest, damit der Lauf nicht wieder wächst.
        self.assertLess(summe, 55000, f"Summe {summe} Bytes; Einzelgrößen {groessen}")

    def test_lehren_ausgelagert(self):
        self.assertIn("Was gut funktioniert", self.lies("examples/antrag-lehren.md"))
        a = self.lies("references/antragspruefung-leipzig.md")
        self.assertNotIn("Was gut funktioniert", a)
        self.assertIn("examples/antrag-lehren.md", a)


if __name__ == "__main__":
    unittest.main(verbosity=2)
