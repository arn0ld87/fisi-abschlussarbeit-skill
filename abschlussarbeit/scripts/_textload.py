"""Gemeinsamer Text-Lader für check_doc.py und check_antrag.py (nur Standardbibliothek).

Formate:
  .md .markdown .txt         UTF-8-Text, direkt gelesen
  .docx .odt .rtf .html .htm Konvertierung mit Pandoc (nach GitHub-Markdown)
  .pdf                       Textextraktion mit pdftotext (poppler), nur mit Textebene

Fehler werden als LoadError gemeldet (Aufrufer beendet mit Exit-Code 2). Nichts wird
stillschweigend übersprungen. Bei konvertierten Formaten kommt eine Warnung mit zurück:
extrahierter Text kann Tabellen, Spalten, Layout, Seitenzahlen und Bildbeschriftungen
verlieren oder verändern. Die Seitenzahl eines PDFs bleibt am PDF selbst zu prüfen.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

TEXT_SUFFIXES = {".md", ".markdown", ".txt", ""}
PANDOC_SUFFIXES = {".docx", ".odt", ".rtf", ".html", ".htm"}
PDF_SUFFIXES = {".pdf"}

CONVERT_WARNING = (
    "Text wurde aus {fmt} extrahiert. Tabellen, Spalten, Layout, Seitenzahlen und "
    "Bildbeschriftungen können verloren gehen oder verändert sein; Summen- und "
    "Layoutbefunde am Original gegenprüfen."
)


class LoadError(Exception):
    """Eingabe nicht lesbar oder Konverter fehlt (Exit-Code 2)."""


@dataclass
class Loaded:
    text: str
    fmt: str
    converted: bool
    warnings: list[str] = field(default_factory=list)


def load(path: Path) -> Loaded:
    if not path.is_file():
        raise LoadError(f"Datei nicht gefunden: {path}")
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        try:
            text = path.read_text(encoding="utf-8-sig")
            if not text.strip():
                raise LoadError(f"{path.name} ist leer.")
            return Loaded(text, suffix.lstrip(".") or "text", False)
        except UnicodeDecodeError as e:
            raise LoadError(
                f"{path.name} ist keine UTF-8-Textdatei ({e.reason}). "
                "Als UTF-8 speichern oder als DOCX/PDF übergeben."
            ) from e
    if suffix in PANDOC_SUFFIXES:
        if not shutil.which("pandoc"):
            raise LoadError(f"pandoc fehlt – {suffix} kann nicht gelesen werden (brew install pandoc).")
        proc = subprocess.run(["pandoc", str(path), "-t", "gfm", "--wrap=none"],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            raise LoadError(f"pandoc konnte {path.name} nicht lesen: {proc.stderr.strip()[:300] or 'unbekannter Fehler'}")
        if not proc.stdout.strip():
            raise LoadError(f"{path.name}: Konvertierung ergab keinen Text.")
        fmt = suffix.lstrip(".").upper()
        return Loaded(proc.stdout, fmt, True, [CONVERT_WARNING.format(fmt=fmt)])
    if suffix in PDF_SUFFIXES:
        if not shutil.which("pdftotext"):
            raise LoadError("pdftotext fehlt – PDF kann nicht gelesen werden (brew install poppler).")
        proc = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True)
        if proc.returncode != 0:
            raise LoadError(f"pdftotext konnte {path.name} nicht lesen: {proc.stderr.strip()[:300] or 'unbekannter Fehler'}")
        if len(proc.stdout.strip()) < 20:
            raise LoadError(
                f"{path.name} enthält keine Textebene (Scan oder reines Bild). "
                "Mit OCR in ein durchsuchbares PDF umwandeln oder die Quelldatei (DOCX/Markdown) prüfen."
            )
        return Loaded(proc.stdout, "PDF", True, [
            CONVERT_WARNING.format(fmt="PDF"),
            "Tabellen aus PDFs erscheinen als Fließtext; Stundenangaben ohne Einheit (h, Std., Stunden) werden nicht erkannt.",
        ])
    raise LoadError(f"Dateiformat {suffix or '(ohne Endung)'} wird nicht unterstützt. "
                    "Unterstützt: .md, .txt, .docx, .odt, .rtf, .html, .pdf (mit Textebene).")
