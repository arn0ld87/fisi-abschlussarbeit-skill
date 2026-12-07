"""Mode catalogue of the abschlussarbeit skill and prompt building.

The prompt text is taken from the skill's own slash-command wrappers
(commands/fisi-<mode>.md) so the GUI never drifts from the skill.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Local checks a mode can offer next to the Claude run.
# Keys refer to actions in runner.LOCAL_ACTIONS.
CHECK_DOC = "check_doc"
CHECK_ANTRAG = "check_antrag"
WIRT = "wirtschaftlichkeit"
EXPORT = "export"


@dataclass(frozen=True)
class Mode:
    key: str
    label: str
    purpose: str
    file_hint: str
    local_actions: tuple[str, ...] = field(default_factory=tuple)
    chat: bool = False  # mode is naturally multi-turn


MODES: tuple[Mode, ...] = (
    Mode("plan", "Planen", "Thema, Projektidee, Machbarkeit, Gliederung, Zeitplan",
         "optional: Notizen, Projektakte oder Antragsentwurf", (CHECK_ANTRAG,), chat=True),
    Mode("write", "Schreiben", "Einen Abschnitt erarbeiten oder überarbeiten",
         "Doku oder Abschnitt, an dem gearbeitet wird", (CHECK_DOC,), chat=True),
    Mode("ihk", "IHK-Prüfung", "Antrag oder Doku gegen IHK-Vorgaben prüfen",
         "Projektantrag oder Projektdokumentation", (CHECK_ANTRAG, CHECK_DOC)),
    Mode("techcheck", "Techcheck", "Technische Aussagen, Konfigs, Rechnungen, Architektur",
         "Doku oder Abschnitt mit technischen Aussagen", (CHECK_DOC, WIRT)),
    Mode("review", "Review", "Fachliches und formales Review einer Doku",
         "Projektdokumentation oder Facharbeit", (CHECK_DOC,)),
    Mode("redteam", "Redteam", "Besonders kritischer Prüfer",
         "Projektdokumentation, Antrag oder Facharbeit", (CHECK_DOC,)),
    Mode("fachgespraech", "Fachgespräch", "Fachgespräch simulieren, Antworten bewerten",
         "Projektdokumentation als Grundlage der Fragen", (), chat=True),
    Mode("sources", "Quellen", "Quellen, Zitate, Aktualität prüfen",
         "Dokument mit Quellenverzeichnis", (CHECK_DOC,)),
    Mode("export", "Export", "Markdown nach DOCX, PDF oder HTML exportieren",
         "Markdown-Datei (.md)", (EXPORT,)),
)

MODE_BY_KEY = {m.key: m for m in MODES}

_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.S)


def command_template(skill_dir: Path, key: str) -> str:
    """Return the body of commands/fisi-<key>.md without frontmatter."""
    if key not in MODE_BY_KEY:
        raise KeyError(f"Unbekannter Modus: {key}")
    path = skill_dir / "commands" / f"fisi-{key}.md"
    text = path.read_text(encoding="utf-8")
    return _FRONTMATTER.sub("", text, count=1).strip()


def build_prompt(skill_dir: Path, key: str, file: str | None, request: str) -> str:
    """Fill $ARGUMENTS of the command wrapper with file and request."""
    parts = []
    if file:
        parts.append(f"Datei: {file}")
    if request.strip():
        parts.append(request.strip())
    arguments = "\n".join(parts) or "(kein Anliegen angegeben – frag nach, was fehlt)"
    template = command_template(skill_dir, key)
    if "$ARGUMENTS" not in template:
        return f"{template}\n\nAnliegen/Datei: {arguments}"
    return template.replace("$ARGUMENTS", arguments)
