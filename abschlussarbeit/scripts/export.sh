#!/usr/bin/env bash
# Export einer Markdown-Arbeit nach PDF (Pandoc → Typst), DOCX oder HTML.
# Aufruf: export.sh <datei.md> <pdf|docx|html> [ausgabedatei]
# Gestaltung des PDF: assets/fisi.typ (Regeln in references/gestaltung.md).
# Optionen per Umgebungsvariable:
#   TYPST=/pfad/zu/typst          Typst-Programm, falls nicht im PATH (PDF)
#   FONT="Carlito"  FONTSIZE=11pt  MARGIN=25mm                    (PDF)
#   ZEILENVORSCHUB=20.14pt        Zeilenabstand im Fließtext; 20.14pt = 1,5-zeilig nach
#                                 Word-Maß bei Carlito 11 pt
#   TABELLENZEILE=13.43pt         Zeilenabstand in Tabellen (einzeilig)
#   MAXIMGHEIGHT=0.45             größte Bildhöhe als Anteil der Satzspiegelhöhe (PDF)
#   FONTPATH=/ordner              weiterer Schriftordner neben assets/fonts
#   DECKBLATT=0|1                 Deckblatt aus dem Front-Matter; Standard: an, sobald das
#                                 Front-Matter „pruefnummer:“ enthält
#   TOC=0                         kein Inhaltsverzeichnis
#   LOF=1 LOT=1                   Abbildungs-/Tabellenverzeichnis im PDF
#   ANTRAG_PDF=antrag.pdf         genehmigter Projektantrag, wird nach dem Inhaltsverzeichnis
#   NACHWEIS_PDF=nachweis.pdf     eingebunden; ebenso das Nachweisblatt (braucht pdfinfo)
#   KURZTITEL="…" FUSSTEXT="…"    Kopfzeile links / Fußzeile links
#   MMDC=/pfad/zu/mmdc            mermaid-cli für ```mermaid-Blöcke
#   REFERENCE_DOCX=vorlage.docx   Word-Formatvorlage (Schule/Betrieb)
#   NUMBER_SECTIONS=1             Pandoc nummeriert die Überschriften (nur wenn das Markdown
#                                 selbst keine Nummern trägt; die Vorlagen tragen sie)
#   FORCE=1                       vorhandene Ausgabedatei ersetzen
# Exit 0 = Datei geschrieben, 2 = nichts geschrieben (Eingabe oder Werkzeug fehlt), 1 = Satzfehler.
set -euo pipefail

# Schalter gelten nur bei 1/true/yes/ja/on; FORCE=0 ist „aus“.
an() { [[ "${1:-}" =~ ^(1|true|yes|ja|on)$ ]]; }
aus() { [[ "${1:-}" =~ ^(0|false|no|nein|off)$ ]]; }
ende() { echo "$1" >&2; exit 2; }
absolut() { (cd "$(dirname "$1")" && printf '%s/%s\n' "$(pwd -P)" "$(basename "$1")"); }

in="${1:?Eingabedatei fehlt}"
fmt="${2:?Format fehlt (pdf|docx|html)}"
out="${3:-${in%.*}.$fmt}"
skill="$(cd "$(dirname "$0")/.." && pwd -P)"

[[ -f "$in" ]] || ende "Eingabedatei nicht gefunden: $in"
[[ "$in" -ef "$out" ]] && ende "Ziel und Quelle sind dieselbe Datei ($in) – nichts geschrieben."
[[ -e "$out" ]] && ! an "${FORCE:-}" && ende "$out existiert bereits – nichts geschrieben. Mit FORCE=1 ersetzen oder dritte Angabe als Zieldatei nutzen."
case "$fmt" in pdf|docx|html) ;; *) ende "Unbekanntes Format: $fmt (pdf|docx|html)" ;; esac
command -v pandoc >/dev/null || ende "pandoc nicht gefunden – bitte installieren (z. B. brew install pandoc)."

tmp="$(mktemp -d -t fisi-export.XXXXXX)"
typ=""
trap 'rm -rf "$tmp"; [[ -n "$typ" ]] && rm -f "$typ"' EXIT

common=(--from=markdown+pipe_tables+grid_tables+yaml_metadata_block+implicit_figures
        --metadata=lang:de-DE --resource-path="$(dirname "$in")")
aus "${TOC:-}" || common+=(--toc --toc-depth=3)
# Die Vorlagen und check_doc.py arbeiten mit Nummern im Markdown („# 1 Einleitung“).
# Pandoc nummeriert deshalb nur auf ausdrücklichen Wunsch, sonst stünde „1 1 Einleitung“ im Ergebnis.
an "${NUMBER_SECTIONS:-}" && common+=(--number-sections)

# Mermaid-Diagramme vorab rendern und als Bild einbinden (PDF und HTML: SVG, DOCX: PNG).
if grep -q '^```mermaid' "$in"; then
  mmdc="${MMDC:-$(command -v mmdc || true)}"
  if [[ -n "$mmdc" ]] && command -v "$mmdc" >/dev/null; then
    export MERMAID_DIR="$tmp" MMDC="$mmdc"
    if [[ "$fmt" == docx ]]; then export MERMAID_FORMAT=png; else export MERMAID_FORMAT=svg; fi
    common+=(--lua-filter="$skill/assets/mermaid.lua")
  else
    echo "Hinweis: Mermaid-Blöcke gefunden, aber mmdc fehlt (npm install -g @mermaid-js/mermaid-cli oder MMDC=/pfad/zu/mmdc) – Diagramme bleiben als Code stehen. Alternativ vorher als Bild rendern und einbinden." >&2
  fi
fi

case "$fmt" in
  docx)
    args=("${common[@]}")
    [[ -n "${REFERENCE_DOCX:-}" ]] && args+=(--reference-doc="$REFERENCE_DOCX")
    pandoc "$in" "${args[@]}" -o "$out"
    echo "DOCX erstellt: $out (Inhaltsverzeichnis in Word mit F9 aktualisieren; Gestaltung nur mit REFERENCE_DOCX)"
    ;;
  pdf)
    typst="${TYPST:-typst}"
    command -v "$typst" >/dev/null || ende "typst nicht gefunden – installieren (https://typst.app, z. B. brew install typst) oder TYPST=/pfad/zu/typst setzen. Nichts geschrieben."
    maxh="${MAXIMGHEIGHT:-0.45}"
    [[ "$maxh" =~ ^(0?\.[0-9]+|1(\.0+)?)$ ]] || ende "MAXIMGHEIGHT muss zwischen 0 und 1 liegen (z. B. 0.45)."
    for wert in "${FONTSIZE:-11pt}" "${ZEILENVORSCHUB:-20.14pt}" "${TABELLENZEILE:-13.43pt}" "${MARGIN:-25mm}"; do
      [[ "$wert" =~ ^[0-9]+(\.[0-9]+)?(pt|mm|cm)$ ]] || ende "Maßangabe nicht lesbar: $wert (erwartet z. B. 11pt, 25mm, 2.5cm)."
    done

    args=("${common[@]}" --to=typst --template="$skill/assets/pandoc-fisi.typ" --wrap=none
          -V mainfont="${FONT:-Carlito}" -V fontsize="${FONTSIZE:-11pt}" -V rand="${MARGIN:-25mm}"
          -V zeilenvorschub="${ZEILENVORSCHUB:-20.14pt}" -V tabellenzeile="${TABELLENZEILE:-13.43pt}"
          -V bildhoehe="$(awk -v h="$maxh" 'BEGIN { printf "%g%%", h * 100 }')")
    an "${LOF:-}" && args+=(-V lof=true)
    an "${LOT:-}" && args+=(-V lot=true)
    [[ -n "${KURZTITEL:-}" ]] && args+=(-M kurztitel="$KURZTITEL")
    [[ -n "${FUSSTEXT:-}" ]] && args+=(-M fusstext="$FUSSTEXT")
    # Deckblatt: ausdrücklich über DECKBLATT, sonst sobald das Front-Matter eine Prüflingsnummer führt.
    if an "${DECKBLATT:-}" || { ! aus "${DECKBLATT:-}" && grep -q '^pruefnummer:' "$in"; }; then
      args+=(-V deckblatt=true)
    fi

    # Antrag und Nachweisblatt als PDF-Seiten einbinden.
    # Als Variable (-V), nicht als Metadatum: Metadaten maskiert Pandoc für Typst (_ wird \_),
    # der Pfad käme verändert an. Maskiert wird hier nur, was eine Typst-Zeichenkette verlangt.
    einbinden=""
    for datei in "${ANTRAG_PDF:-}" "${NACHWEIS_PDF:-}"; do
      [[ -z "$datei" ]] && continue
      [[ -f "$datei" ]] || ende "Einzubindende PDF nicht gefunden: $datei"
      command -v pdfinfo >/dev/null || ende "pdfinfo (poppler) fehlt – wird gebraucht, um die Seitenzahl von $datei zu lesen. Nichts geschrieben."
      seiten="$(pdfinfo "$datei" 2>/dev/null | awk '/^Pages:/ { print $2 }')"
      [[ "$seiten" =~ ^[0-9]+$ ]] || ende "Seitenzahl von $datei nicht lesbar (keine gültige PDF?). Nichts geschrieben."
      pfad="$(absolut "$datei")"
      pfad="${pfad//\\/\\\\}"
      pfad="${pfad//\"/\\\"}"
      einbinden+="(\"$pfad\", $seiten), "
    done
    [[ -n "$einbinden" ]] && args+=(-V einbinden="$einbinden")

    # Die Typst-Quelle liegt neben der Markdown-Datei, damit relative Bildpfade stimmen.
    typ="$(dirname "$in")/.fisi-export-$$.typ"
    pandoc "$in" "${args[@]}" -o "$typ" || { echo "Pandoc konnte die Typst-Quelle nicht erzeugen." >&2; exit 1; }
    fonts=(--font-path "$skill/assets/fonts")
    [[ -n "${FONTPATH:-}" ]] && fonts+=(--font-path "$FONTPATH")
    if ! "$typst" compile --root / "${fonts[@]}" "$typ" "$tmp/out.pdf" 2> "$tmp/typst.log"; then
      echo "Typst-Lauf fehlgeschlagen:" >&2
      head -40 "$tmp/typst.log" >&2
      exit 1
    fi
    grep -i 'warning' -A4 "$tmp/typst.log" | head -20 >&2 || true
    mv "$tmp/out.pdf" "$out"
    echo "PDF erstellt: $out (prüfen mit: python3 scripts/check_pdf.py \"$out\" --quelle \"$in\")"
    ;;
  html)
    pandoc "$in" "${common[@]}" --standalone --embed-resources \
      --metadata=title-prefix:"" -o "$out" 2>/dev/null \
    || pandoc "$in" "${common[@]}" --standalone -o "$out"
    echo "HTML erstellt: $out"
    ;;
esac
