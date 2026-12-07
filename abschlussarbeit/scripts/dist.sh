#!/usr/bin/env bash
# Baut das Upload-Paket des Skills: ../abschlussarbeit-<Version>.zip
# Enthält nur den Skill. Laufarchiv, Caches, Git- und Editor-Daten bleiben draußen.
# Aufruf: scripts/dist.sh [zieldatei.zip]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
name="$(basename "$root")"
version="$(sed -n 's/^## \([0-9][0-9.]*\).*/\1/p' "$root/CHANGELOG.md" | head -1)"
out="${1:-$(dirname "$root")/$name-${version:-dev}.zip}"
case "$out" in /*) ;; *) out="$PWD/$out" ;; esac   # relatives Ziel gilt ab dem Aufrufverzeichnis
command -v zip >/dev/null || { echo "zip nicht gefunden." >&2; exit 2; }
[[ -e "$out" ]] && [[ ! "${FORCE:-}" =~ ^(1|true|yes|ja|on)$ ]] && { echo "$out existiert bereits. Mit FORCE=1 ersetzen." >&2; exit 2; }
rm -f "$out"
cd "$(dirname "$root")"
zip -qr "$out" "$name" \
  -x "$name/.git/*" "$name/.claude/*" "$name/tests/runs/*" \
     '*/__pycache__/*' '*.pyc' '*.DS_Store' "$name/.gitignore"
echo "Paket: $out ($(du -h "$out" | cut -f1), $(unzip -l "$out" | tail -1 | awk '{print $2}') Dateien)"
