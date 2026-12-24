"""Any other document becomes a page that keeps its headings, lists and tables."""

from __future__ import annotations

import re
from pathlib import PurePath

from orbit.nlp.text import clip, squash

from .document import Extracted, to_markdown
from .schemas import DraftWarning, NotesDraft

MAX_MARKDOWN = 400_000


def parse_notes(doc: Extracted, *, name: str = "") -> NotesDraft:
    lines = list(doc.lines)
    title = ""
    if lines and lines[0].kind == "heading":
        title = lines[0].text
        lines = lines[1:]  # the page already shows its title
    elif lines and len(lines) > 1 and len(lines[0].text) <= 80 and lines[0].kind == "text" and not lines[0].text.endswith((".", ",", ";", ":")):
        title = lines[0].text
        lines = lines[1:]
    source = doc.text if doc.meta.get("format") in ("md", "markdown") else to_markdown(lines, equations=True)
    if doc.meta.get("format") in ("md", "markdown") and title:
        source = re.sub(r"\A\s*#{1,6}\s+.*\n+", "", source, count=1)
    if not title:
        title = squash(re.sub(r"[_\-.]+", " ", PurePath(name).stem))
        title = title[:1].upper() + title[1:]
    warnings = []
    if len(source) > MAX_MARKDOWN:
        source = source[:MAX_MARKDOWN]
        warnings.append(DraftWarning(code="truncated"))
    return NotesDraft(title=clip(title, 300), markdown=source.strip() + "\n", warnings=warnings)
