"""A document as a sequence of lines: the common ground between file formats and parsers.

Every format is reduced to headings, paragraphs, list items and table rows in reading order. The same structure can
be written as Markdown and read back, so a stored import can be parsed again without the original file.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Any, Literal

from orbit.nlp.text import DASHES, clean, squash

LineKind = Literal["heading", "text", "bullet", "row"]


@dataclass(slots=True)
class Line:
    text: str
    kind: LineKind = "text"
    level: int = 0  # heading depth (1 is the title) or list nesting (0 is the outer list)
    marker: str = ""  # "3." of a numbered item
    done: bool | None = None  # state of a checkbox
    links: list[tuple[str, str]] = field(default_factory=list)  # (title, url)
    rich: str = ""  # the text with its equations as LaTeX, when it has any
    cells: list[str] = field(default_factory=list)  # table rows only
    table: int = -1

    @property
    def number(self) -> int | None:
        digits = re.match(r"\(?(\d{1,3})[.)]", self.marker)
        return int(digits[1]) if digits else None


@dataclass(slots=True)
class Table:
    """Rows of equal length. Text of merged cells is repeated in every position they cover."""

    rows: list[list[str]]
    title: str = ""

    @property
    def width(self) -> int:
        return max((len(r) for r in self.rows), default=0)


@dataclass(slots=True)
class Extracted:
    text: str
    tables: list[Table]
    lines: list[Line]
    meta: dict[str, Any] = field(default_factory=dict)


class Builder:
    """Collects lines and tables in reading order."""

    def __init__(self) -> None:
        self.lines: list[Line] = []
        self.tables: list[Table] = []

    def add(self, line: Line) -> None:
        if line.text or line.cells:
            self.lines.append(line)

    def table(self, rows: Iterable[Sequence[str]], title: str = "") -> None:
        kept = [[c.strip() for c in r] for r in rows if any(c.strip() for c in r)]
        if not kept:
            return
        width = max(len(r) for r in kept)
        kept = [r + [""] * (width - len(r)) for r in kept]
        used = [i for i in range(width) if any(r[i] for r in kept)]
        kept = [[r[i] for i in used] for r in kept]
        if len(used) == 1:
            for r in kept:
                for part in r[0].split("\n"):
                    self.add(plain_line(part))
            return
        index = len(self.tables)
        self.tables.append(Table(kept, title))
        for r in kept:
            self.lines.append(Line(row_text(r), "row", cells=r, table=index))

    def result(self, text: str | None = None, **meta: Any) -> Extracted:
        return Extracted(to_markdown(self.lines) if text is None else text, self.tables, self.lines, meta)


def row_text(cells: Sequence[str]) -> str:
    """A row as one readable line; the text of merged cells is written once."""
    out: list[str] = []
    for cell in cells:
        value = squash(cell)
        if value and not (out and out[-1] == value and len(value) > 3):
            out.append(value)
    return " | ".join(out)


# --- limits for the rules --------------------------------------------------------------------------

LONGEST_LINE, LONGEST_CELL = 1000, 3000
_DEBRIS = re.compile(r"(?<!\S)(?!(?:https?://|www\.)\S{0,600}(?:\s|$))\S{120,}|[\W_]{80,}")
_STOP = re.compile(r"[.!?;]\s")


def readable(doc: Extracted) -> Extracted:
    """The document as the rules see it.

    They look at one line at a time, and their work grows much faster than the line. Nobody writes words of a hundred
    letters, so embedded pictures and other debris are cut short, and a paragraph of several pages is taken apart
    between its sentences.
    """
    lines: list[Line] = []
    for line in doc.lines:
        if line.kind == "row":
            cells = [_shortened(c)[:LONGEST_CELL] for c in line.cells]
            lines.append(line if cells == line.cells else replace(line, text=row_text(cells), cells=cells))
            continue
        first, *rest = _pieces(_shortened(line.text))
        lines.append(line if first == line.text else replace(line, text=first))
        lines += [Line(text) for text in rest]
    tables = [replace(t, rows=[[_shortened(c)[:LONGEST_CELL] for c in r] for r in t.rows]) for t in doc.tables]
    return replace(doc, text=_shortened(doc.text), tables=tables, lines=lines)


def _shortened(text: str) -> str:
    return _DEBRIS.sub(lambda m: m[0][:120] if m[0][0].isalnum() else m[0][:80], text) if len(text) > 80 else text


def _pieces(text: str) -> list[str]:
    out, start = [], 0
    while len(text) - start > LONGEST_LINE:
        middle, end = start + LONGEST_LINE // 2, start + LONGEST_LINE
        cut = max((m.end() for m in _STOP.finditer(text, middle, end)), default=0) or text.rfind(" ", middle, end) + 1 or end
        out.append(text[start:cut].strip())
        start = cut
    return [*out, text[start:].strip()] if out else [text]


# --- inline markup ---------------------------------------------------------------------------------

URL = re.compile(r"(?:https?://|www\.)[^\s<>\"'«»|]+[^\s<>\"'«»|.,;:!?)\]]", re.IGNORECASE)
_IMAGE = re.compile(r"!\[([^\[\]]*)\]\([^()]*\)")
_LINK = re.compile(r"\[([^\[\]]+)\]\(\s*<?([^\s()<>]+(?:\([^\s()]*\)[^\s()<>]*)?)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)")
_AUTOLINK = re.compile(r"<((?:https?://|mailto:)[^>\s]+)>")
_TAG = re.compile(r"</?(?:b|i|u|em|strong|span|p|div|sup|sub|font|small|center|a|code|kbd|mark|h[1-6])(?:\s[^<>]*)?/?>", re.IGNORECASE)
_BREAK = re.compile(r"\s*<br\s*/?>\s*", re.IGNORECASE)
# Each of these stops at the next mark of its kind. Looking further would take minutes for a long line full of them.
_MARKS = (
    re.compile(r"(\*\*\*|___)(?=\S)((?:(?!\1).)+)(?<=\S)\1"),
    re.compile(r"(\*\*|__)(?=\S)((?:(?!\1).)+)(?<=\S)\1"),
    re.compile(r"(?<![\w*])(\*)(?=[^\s*])([^*]+?)(?<=\S)\1(?![\w*])"),
    re.compile(r"(?<![\w_])(_)(?=[^\s_])([^_]+?)(?<=\S)\1(?![\w_])"),
    re.compile(r"(~~)(?=\S)((?:(?!\1).)+)(?<=\S)\1"),
    re.compile(r"(?<!`)(`+)([^`]+)\1"),
)
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~>])")


def strip_markup(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Plain text of a Markdown line and the links found in it."""
    links: list[tuple[str, str]] = []

    def keep_title(m: re.Match[str]) -> str:
        links.append((squash(strip_markup(m[1])[0]), m[2]))
        return m[1]

    text = _IMAGE.sub(r"\1", text)
    text = _LINK.sub(keep_title, text)
    text = _AUTOLINK.sub(lambda m: m[1].removeprefix("mailto:"), text)
    text = _BREAK.sub("\n", text)
    text = _TAG.sub("", text)
    for pattern in _MARKS:
        text = pattern.sub(r"\2", text)
    text = _ESCAPE.sub(r"\1", text)
    links += [(m.group(), m.group()) for m in URL.finditer(text) if m.group() not in {t for t, _ in links}]
    return text.strip(), links


# --- reading text ----------------------------------------------------------------------------------

BULLET = re.compile(
    r"^(?P<indent>\s*)(?P<mark>[-*+•·▪▫◦‣●○■□➢➤►→–—]|\(?\d{1,3}[.)]|\(?[a-zа-я]\))\s+(?P<rest>\S.*)$", re.IGNORECASE
)
_CHECKBOX = re.compile(r"^(?:\[(?P<box>[ xXхХ✓✔vV]?)\]|(?P<sign>[☐☑☒✅✔✓]))\s*")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s*(\S.*?)\s*#*\s*$")
_UNDERLINE = re.compile(r"^\s{0,3}(=+|-+)\s*$")
_RULE = re.compile(rf"^\s*(?:[{DASHES}*_=~─━]\s?){{3,}}\s*$")
_DELIMITERS = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
_GRID_BORDER = re.compile(r"^\s*\+(?:[-=]+\+)+\s*$")
_FENCE = re.compile(r"^\s*(```+|~~~+)")
LABEL = re.compile(r"^(?:[A-ZА-ЯЁ][^:|;.!?]{1,45}\.?|(?:e-?mail|tel|phone|office|тел|почта|кабинет|ауд)\w*\.?):(?:\s|$)")
_CELL = re.compile(r"\S+(?:[^\S\t]\S+)*")  # words with single spaces between them
STARTS_ITEM = re.compile(
    r"^(?:week|wk|неделя|нед|тема|topic|module|модуль|lecture|лекция|hw|дз|lab|лаб|quiz|рк|кр)\w*\.?\s*[№#]?\s*\d", re.IGNORECASE
)
STARTS_DATE = re.compile(r"^(?:\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?(?!\d)|\d{4}-\d\d-\d\d)")
_SENTENCE_END = re.compile(r"[.!?;:]\W*$")


def starts_new(text: str, previous: str) -> bool:
    """A line that begins a new entry even though the line before it is full."""
    if BULLET.match(text) or LABEL.match(text) or STARTS_ITEM.match(text):
        return True
    return STARTS_DATE.match(text) is not None and _SENTENCE_END.search(previous) is not None


# Messengers have no lists: "🔴 ИДЗ 1 — 25.01" is one when several lines start with a pictogram.
_PICTOGRAM = re.compile(r"^(\s*)(?:(?![☐☑☒✅✔✓])[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]\ufe0f?\s*)+(?=\S)")


def _pictogram_lists(lines: list[str]) -> list[str]:
    return [_PICTOGRAM.sub(r"\1• ", x) for x in lines] if sum(bool(_PICTOGRAM.match(x)) for x in lines) >= 2 else lines


def read_text(text: str) -> Extracted:
    """Read Markdown or plain text, including aligned columns, pasted tables and hard-wrapped paragraphs."""
    text = clean(text)
    source = _pictogram_lists(_front_matter(text.split("\n")))
    reader = _TextReader(source)
    reader.run()
    if not any(line.kind == "heading" for line in reader.out.lines):
        _guess_headings(reader.out.lines, reader.spaced)
    return reader.out.result(text)


def _front_matter(lines: list[str]) -> list[str]:
    if lines and lines[0].strip() == "---":
        for i, line in enumerate(lines[1:40], start=1):
            if line.strip() == "---":
                return [x for x in lines[1:i] if x.strip()] + [""] + lines[i + 1 :]
    return lines


class _TextReader:
    def __init__(self, lines: list[str]):
        self.raw = lines
        self.out = Builder()
        self.spaced: set[int] = set()  # indexes of lines that stand between blank lines
        self.width = _wrap_width(lines)

    def run(self) -> None:
        i, blank = 0, True
        while i < len(self.raw):
            line = self.raw[i]
            if not line.strip():
                i, blank = i + 1, True
                continue
            if blank:
                self.spaced.add(len(self.out.lines))
            blank = False
            i = self._take(i)

    def _take(self, i: int) -> int:
        line = self.raw[i]
        following = self.raw[i + 1] if i + 1 < len(self.raw) else ""
        if fence := _FENCE.match(line):
            return self._code(i, fence[1])
        if m := _HEADING.match(line):
            if m[2].strip("#* "):
                self._add(m[2], kind="heading", level=len(m[1]))
            return i + 1
        for reader in (self._pipe_table, self._tab_table, self._aligned_table):
            end = reader(i)
            if end:
                return end
        if _RULE.match(line):
            return i + 1
        if (under := _UNDERLINE.match(following)) and len(under[1]) >= 3 and not BULLET.match(line) and len(line) < 120:
            self._add(line, kind="heading", level=1 if under[1][0] == "=" else 2)
            return i + 2
        return self._paragraph(i)

    def _add(self, text: str, **attrs: Any) -> None:
        plain, links = strip_markup(text)
        # A <br> inside a paragraph is a deliberate line break.
        for n, part in enumerate(plain.split("\n")):
            self.out.add(Line(squash(part), links=links if n == 0 else [], **attrs))

    def _code(self, i: int, fence: str) -> int:
        end = i + 1
        while end < len(self.raw) and not self.raw[end].strip().startswith(fence[:3]):
            self.out.add(Line(self.raw[end].strip()))
            end += 1
        return end + 1

    def _paragraph(self, i: int) -> int:
        line = self.raw[i].strip()
        m = BULLET.match(self.raw[i])
        if line.startswith(">"):
            line, m = line.lstrip("> "), None
        attrs: dict[str, Any] = {}
        if m:
            attrs = {"kind": "bullet", "level": _indent(m["indent"]) // 2, "marker": _marker(m["mark"])}
            line = m["rest"]
        if box := _CHECKBOX.match(line):
            attrs["done"] = (box["box"] or "").strip() != "" if box["box"] is not None else box["sign"] in "☑☒✅✔✓"
            attrs.setdefault("kind", "bullet")
            line = line[box.end() :]
        parts = [line]
        end = i + 1
        while end < len(self.raw) and self._continues(self.raw[end - 1], self.raw[end], bullet=m is not None):
            parts.append(self.raw[end].strip().lstrip("> "))
            end += 1
        self._add(join_wrapped(parts), **attrs)
        return end

    def _continues(self, line: str, following: str, *, bullet: bool) -> bool:
        """Whether a line break is only there because the line was full."""
        text = following.strip()
        if not text or BULLET.match(following) or _HEADING.match(following) or _RULE.match(following):
            return False
        if _FENCE.match(following) or "|" in following or _GRID_BORDER.match(following) or line.endswith("  "):
            return False
        if bullet and len(following) - len(following.lstrip()) >= 2 and not LABEL.match(text):
            return True
        if starts_new(text, line) or STARTS_DATE.match(text) or line.rstrip().endswith((":", ";")):
            return False
        if text[0].islower() and len(line.strip()) >= 30:
            return True
        first = text.split(" ", 1)[0]
        return self.width > 0 and len(line.rstrip()) + 1 + len(first) > self.width

    # -- tables --

    def _pipe_table(self, i: int) -> int:
        end = i
        while end < len(self.raw) and ("|" in self.raw[end] or _GRID_BORDER.match(self.raw[end])) and self.raw[end].strip():
            end += 1
        block = self.raw[i:end]
        if len(block) < 2:
            return 0
        grid = any(_GRID_BORDER.match(b) for b in block)
        framed = all(b.strip().startswith("|") for b in block) or any(_DELIMITERS.match(b) and "-" in b for b in block)
        if not (grid or framed) and len({b.count("|") for b in block}) > 1:
            return 0
        rows: list[list[str]] = []
        fresh = True
        for line in block:
            if _GRID_BORDER.match(line) or (_DELIMITERS.match(line) and "-" in line):
                fresh = True
                continue
            cells = [strip_markup(c)[0] for c in re.split(r"(?<!\\)\|", line.strip().removeprefix("|").removesuffix("|"))]
            if grid and not fresh and rows and len(cells) == len(rows[-1]):
                rows[-1] = [squash(f"{a} {b}") for a, b in zip(rows[-1], cells, strict=True)]
            else:
                rows.append(cells)
            fresh = False
        self.out.table(rows)
        return end

    def _tab_table(self, i: int) -> int:
        end = i
        while end < len(self.raw) and "\t" in self.raw[end].strip():
            end += 1
        if end - i < 2:
            return 0
        rows = [[strip_markup(c)[0] for c in re.split(r"\t+", r.strip())] for r in self.raw[i:end]]
        if Counter(map(len, rows)).most_common(1)[0][1] < len(rows) * 0.5:
            return 0
        self.out.table(rows)
        return end

    def _aligned_table(self, i: int) -> int:
        """Columns lined up with spaces, as in text copied from a PDF or typed by hand."""
        split: list[list[tuple[int, str]]] = []
        end = i
        while end < len(self.raw) and self.raw[end].strip():
            # Two spaces after a full stop are typing style, not a column.
            line = re.sub(r"(?<=[.!?])  (?=\S)", " ", self.raw[end].expandtabs(8))
            pieces = [(m.start(), m.group()) for m in _CELL.finditer(line)]
            if len(pieces) < 2 and not (split and pieces and pieces[0][0] >= 8):
                if _RULE.match(line) and split:
                    end += 1
                    continue
                break
            split.append(pieces)
            end += 1
        if len([s for s in split if len(s) > 1]) < 2 or not split or len(split[0]) < 2:
            return 0
        starts = [p for p, _ in max(split, key=len)]
        rows: list[list[str]] = []
        placed = total = 0
        for pieces in split:
            row = [""] * len(starts)
            for position, value in pieces:
                column = min(range(len(starts)), key=lambda c: abs(starts[c] - position))
                total += 1
                placed += abs(starts[column] - position) <= 3
                row[column] = squash(f"{row[column]} {value}")
            if rows and not row[0] and sum(map(bool, row)) == 1:
                rows[-1] = [squash(f"{a} {b}") for a, b in zip(rows[-1], row, strict=True)]
            else:
                rows.append(row)
        if placed < total * 0.7:
            return 0
        self.out.table([[re.sub(r"^[-•*]\s+", "", strip_markup(c)[0]) for c in r] for r in rows])
        return end


def _indent(blank: str) -> int:
    return len(blank.expandtabs(4))


def _marker(mark: str) -> str:
    return mark if re.search(r"[\da-zа-я]", mark, re.IGNORECASE) else ""


def _wrap_width(lines: list[str]) -> int:
    """Column at which a hard-wrapped text was broken, or 0 when lines are whole paragraphs."""
    inner = [len(a.rstrip()) for a, b in pairwise(lines) if a.strip() and b.strip() and "|" not in a]
    long = sorted(n for n in inner if n >= 50)
    if len(long) < 3 or long[-1] > 200:
        return 0
    width = long[int(len(long) * 0.9)] if len(long) > 10 else long[-1]
    return width if width <= 130 else 0


def join_wrapped(parts: Sequence[str]) -> str:
    """Join the lines of one paragraph, mending words that were hyphenated at the break."""
    text = parts[0].strip() if parts else ""
    for part in parts[1:]:
        part = part.strip()
        if re.search(r"[^\W\d_]{2}[-‐]$", text) and re.match(r"[a-zа-яё]{2}", part):
            text = text[:-1] + part
        else:
            text = f"{text} {part}"
    return text


def plain_line(text: str) -> Line:
    """One line of already separated text, recognising list markers and checkboxes."""
    text = squash(text)
    attrs: dict[str, Any] = {}
    if m := BULLET.match(text):
        attrs = {"kind": "bullet", "marker": _marker(m["mark"])}
        text = m["rest"]
    if box := _CHECKBOX.match(text):
        attrs |= {"kind": "bullet", "done": box["sign"] in "☑☒✅✔✓" if box["sign"] else bool((box["box"] or "").strip())}
        text = text[box.end() :]
    return Line(text, links=[(m.group(), m.group()) for m in URL.finditer(text)], **attrs)


def _guess_headings(lines: list[Line], spaced: set[int]) -> None:
    """Plain text has no heading marks; capitals, numbering and blank lines around show them."""
    for i, line in enumerate(lines):
        text = line.text
        if line.kind == "row" or len(text) > 90 or not re.search(r"[^\W\d_]{3}", text) or text.endswith((".", ";", ",")):
            continue
        letters = [c for c in text if c.isalpha()]
        alone = i in spaced and (i + 1 in spaced or i + 1 == len(lines) or lines[i + 1].kind in ("bullet", "row"))
        capitals = len(letters) >= 4 and all(c.isupper() for c in letters) and (alone or i in spaced or len(text.split()) > 1)
        numbered = line.kind == "bullet" and line.number is not None and i in spaced and i + 1 < len(lines)
        neighbour = numbered and lines[i + 1].kind == "bullet" and lines[i + 1].number == (line.number or 0) + 1
        section = numbered and not neighbour and len(text) <= 60 and not re.search(r"\d|:.", text)
        if section or (capitals and line.kind == "text"):
            line.kind, line.level = "heading", 2
        elif text.endswith(":") and line.kind == "text" and len(text) <= 60 and i in spaced:
            line.kind, line.level, line.text = "heading", 3, text.rstrip(": ")


# --- writing Markdown ------------------------------------------------------------------------------


def _cell(text: str) -> str:
    return re.sub(r"\s*\n\s*", "<br>", text.strip()).replace("|", "\\|")


def to_markdown(lines: Sequence[Line], *, equations: bool = False) -> str:
    """With `equations` they are written as LaTeX, for notes. Everything that is parsed further needs them as plain text."""
    out: list[str] = []
    previous: Line | None = None
    for line in lines:
        same_list = previous is not None and previous.kind == line.kind == "bullet"
        same_table = previous is not None and previous.kind == line.kind == "row" and previous.table == line.table
        if previous is not None and not (same_list or same_table):
            out.append("")
        if line.kind == "row":
            out.append("| " + " | ".join(map(_cell, line.cells)) + " |")
            if not same_table:
                out.append("|" + " --- |" * len(line.cells))
        elif line.kind == "heading":
            out.append("#" * min(max(line.level, 1), 6) + " " + ((equations and line.rich) or line.text))
        elif line.kind == "bullet":
            box = "" if line.done is None else ("[x] " if line.done else "[ ] ")
            out.append("  " * line.level + (line.marker or "-") + " " + box + _with_links(line, equations))
        else:
            out.append(_with_links(line, equations))
        previous = line
    return "\n".join(out).strip() + "\n"


def _with_links(line: Line, equations: bool) -> str:
    text = (equations and line.rich) or line.text
    for title, url in line.links:
        if url in text:
            continue
        text = text.replace(title, f"[{title}]({url})", 1) if title and title in text else f"{text} <{url}>"
    return text
