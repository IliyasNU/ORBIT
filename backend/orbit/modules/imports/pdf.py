"""PDF text in reading order. Uses positions on the page to tell columns, tables and wrapped lines apart."""

from __future__ import annotations

import io
import logging
import re
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from statistics import median
from typing import Any

import pdfplumber

from orbit.core.errors import OrbitError
from orbit.nlp.text import clean, squash

from .document import BULLET, Builder, Extracted, Line, join_wrapped, plain_line, row_text, starts_new

logging.getLogger("pdfminer").setLevel(logging.ERROR)

MAX_PAGES = 60
MAX_SECONDS = 40.0

_BOLD = re.compile(r"bold|black|heavy|demi|semibold|cmbx|cmssbx|sfbx", re.IGNORECASE)
_PAGE_NUMBER = re.compile(r"^[\s–—-]*(?:page|стр(?:аница|\.)?|бет)?\s*\d{1,3}\s*(?:(?:of|из|/)\s*\d{1,3})?[\s–—-]*$", re.IGNORECASE)
_BULLET_MARK = re.compile(r"^(?:[-*+•·▪▫◦‣●○■□➢►–—]|\(?\d{1,2}[.)]|\(?[a-zа-я]\)|o)$")
# A list marker from a font without a character map.
_UNMAPPED_BULLET = re.compile(r"^\(cid:\d+\)$")
_SPACED_LETTERS = re.compile(r"(?<!\S)(?:[^\W\d_]\s){3,}[^\W\d_](?!\S)")


@dataclass(slots=True)
class Span:
    """Consecutive words without a column gap between them."""

    text: str
    x0: float
    x1: float
    first_word: float  # width of the first word
    bold: bool


@dataclass(slots=True)
class Row:
    spans: list[Span]
    top: float
    bottom: float
    size: float

    @property
    def x0(self) -> float:
        return self.spans[0].x0

    @property
    def x1(self) -> float:
        return self.spans[-1].x1

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.spans)

    @property
    def bold(self) -> bool:
        return all(s.bold for s in self.spans)


@dataclass(slots=True)
class Grid:
    """A table drawn with lines."""

    top: float
    bottom: float
    edges: list[float]
    rows: list[list[str]]


@dataclass(slots=True)
class Page:
    width: float
    height: float
    rows: list[Row]
    grids: list[Grid]
    images: int = 0
    links: list[tuple[float, float, float, str]] = field(default_factory=list)


def read_pdf(data: bytes) -> Extracted:
    pages, total = _load(data)
    chars = sum(len(r.text) for p in pages for r in p.rows) + sum(
        len(c) for p in pages for g in p.grids for r in g.rows for c in r
    )
    unmapped = sum(r.text.count("(cid:") for p in pages for r in p.rows)
    empty = chars < 40 * len(pages) and (chars < 20 or any(p.images for p in pages))
    if empty or unmapped * 6 > chars:
        raise OrbitError("scanned_pdf", status=422)
    _drop_page_furniture(pages)
    body = _body_size(pages)
    out = Builder()
    previous: Grid | None = None
    for page in pages:
        previous = _emit(page, body, out, previous)
    meta: dict[str, Any] = {"format": "pdf", "pages": total}
    if total > len(pages):
        meta["truncated"] = len(pages)
    return out.result(**meta)


# --- loading ---------------------------------------------------------------------------------------


def _load(data: bytes) -> tuple[list[Page], int]:
    started = time.monotonic()
    pages: list[Page] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            total = len(pdf.pages)
            for source in pdf.pages[:MAX_PAGES]:
                pages.append(_page(source))
                source.close()
                if time.monotonic() - started > MAX_SECONDS:
                    break
    except OrbitError:
        raise
    except Exception as exc:
        reason = "password" if "password" in type(exc).__name__.lower() + str(exc).lower() else "damaged"
        raise OrbitError("unreadable_file", status=422, reason=reason) from exc
    if not pages:
        raise OrbitError("unreadable_file", status=422, reason="empty")
    return pages, total


def _page(source: Any) -> Page:
    page = source.dedupe_chars(tolerance=0.8)
    words = page.extract_words(x_tolerance_ratio=0.16, y_tolerance=2.5, extra_attrs=["size", "fontname"])
    words = [w for w in words if w.get("upright", True) and w["text"].strip()]
    for w in words:
        w["text"] = _UNMAPPED_BULLET.sub("•", w["text"])
    grids: list[Grid] = []
    for table in page.find_tables():
        grid = _grid(table.cells, words)
        if grid:
            grids.append(grid)
            x0, top, x1, bottom = table.bbox
            words = [
                w for w in words
                if not (x0 - 1 <= (w["x0"] + w["x1"]) / 2 <= x1 + 1 and top - 1 <= (w["top"] + w["bottom"]) / 2 <= bottom + 1)
            ]  # fmt: skip
    links = [(a["x0"], a["top"], a["bottom"], a["uri"]) for a in page.annots if a.get("uri")]
    return Page(float(page.width), float(page.height), _rows(words), grids, len(page.images), links)


def _rows(words: list[dict[str, Any]]) -> list[Row]:
    """Group words that share a baseline."""
    groups: list[list[dict[str, Any]]] = []
    for w in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        for group in reversed(groups[-4:]):
            reference = max(group, key=lambda g: g["size"])
            overlap = min(w["bottom"], reference["bottom"]) - max(w["top"], reference["top"])
            if overlap > 0.55 * min(w["bottom"] - w["top"], reference["bottom"] - reference["top"]):
                group.append(w)
                break
        else:
            groups.append([w])
    rows = [_row(sorted(g, key=lambda w: w["x0"])) for g in groups]
    return sorted(rows, key=lambda r: r.top)


def _row(words: list[dict[str, Any]]) -> Row:
    weights: Counter[float] = Counter()
    for w in words:
        weights[round(w["size"], 1)] += len(w["text"])  # a large bullet does not make the line large
    size = weights.most_common(1)[0][0]
    gap = 1.25 * size
    spaces = [b["x0"] - a["x1"] for a, b in pairwise(words)]
    if len(spaces) > 3 and max(spaces) < 1.4 * min(spaces):
        gap = max(spaces) + 1  # a stretched line of justified text
    spans: list[list[dict[str, Any]]] = [[words[0]]]
    for a, b in pairwise(words):
        marker = len(spans[-1]) == 1 and _BULLET_MARK.match(clean(a["text"]))
        if b["x0"] - a["x1"] > gap and not marker and not a["text"].endswith("...") and not b["text"].startswith("..."):
            spans.append([b])
        else:
            spans[-1].append(b)
    return Row(
        [_span(s) for s in spans], min(w["top"] for w in words), max(w["bottom"] for w in words), size
    )


def _span(words: list[dict[str, Any]]) -> Span:
    text = words[0]["text"]
    for a, b in pairwise(words):
        raised = b["size"] < 0.8 * a["size"] and b["x0"] - a["x1"] < 1.5
        if raised and re.search(r"(?<!\d)\d{1,2}$", a["text"]) and re.match(r"[0-5]\d(?!\d)", b["text"]):
            text += ":" + b["text"]  # 9⁰⁰ in printed timetables
        elif raised or b["x0"] - a["x1"] < 0.05 * a["size"]:
            text += b["text"]
        else:
            text += " " + b["text"]
    text = squash(clean(text))
    text = _SPACED_LETTERS.sub(lambda m: m.group().replace(" ", ""), text)
    text = re.sub(r"^(\d{1,2}[.)])(?=[^\W\d_]{2})", r"\1 ", text)
    bold = all(_BOLD.search(w["fontname"]) for w in words if re.search(r"\w", w["text"])) and bool(re.search(r"\w", text))
    return Span(text, words[0]["x0"], words[-1]["x1"], words[0]["x1"] - words[0]["x0"], bold)


# --- drawn tables ----------------------------------------------------------------------------------


def _edges(values: Iterable[float], tolerance: float = 3.0) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > tolerance:
            out.append(v)
    return out


def _nearest(edges: Sequence[float], value: float) -> int:
    return min(range(len(edges)), key=lambda i: abs(edges[i] - value))


def _grid(cells: Sequence[tuple[float, float, float, float]], words: list[dict[str, Any]]) -> Grid | None:
    xs, ys = _edges(v for c in cells for v in (c[0], c[2])), _edges(v for c in cells for v in (c[1], c[3]))
    if len(xs) < 3 or len(ys) < 2 or len(cells) < 2:
        return None
    rows = [[""] * (len(xs) - 1) for _ in ys[1:]]
    filled = 0
    for x0, top, x1, bottom in cells:
        inside = [
            w for w in words
            if x0 - 0.5 <= (w["x0"] + w["x1"]) / 2 <= x1 + 0.5 and top - 0.5 <= (w["top"] + w["bottom"]) / 2 <= bottom + 0.5
        ]  # fmt: skip
        text = _cell_text(inside, x0, x1)
        filled += bool(text)
        for r in range(_nearest(ys, top), max(_nearest(ys, bottom), _nearest(ys, top) + 1)):
            for c in range(_nearest(xs, x0), max(_nearest(xs, x1), _nearest(xs, x0) + 1)):
                if r < len(rows) and c < len(rows[r]):
                    rows[r][c] = text
    return Grid(ys[0], ys[-1], xs, rows) if filled >= 2 else None


def _cell_text(words: list[dict[str, Any]], x0: float, x1: float) -> str:
    if not words:
        return ""
    rows = _rows(words)
    padding = max(1.5, min(r.x0 for r in rows) - x0)
    room = (x1 - x0) - 2 * min(padding, 8.0)
    parts: list[list[str]] = []
    last: Row | None = None
    for row in rows:
        if last is not None and _wrapped(last, row, room) and not _new_item(row.text, last.text):
            parts[-1].append(row.text)
        else:
            parts.append([row.text])
        last = row
    return "\n".join(join_wrapped(p) for p in parts)


def _wrapped(a: Row, b: Row, room: float) -> bool:
    """The first word of the next line would not have fitted on this one, so the break is not intentional."""
    space = 0.25 * a.size
    return (a.x1 - a.x0) + space + b.spans[0].first_word > room - 0.35 * a.size


def _new_item(text: str, previous: str) -> bool:
    return starts_new(text, previous) and not previous.endswith((",", "-", "–", "—"))


# --- page furniture --------------------------------------------------------------------------------


def _drop_page_furniture(pages: list[Page]) -> None:
    """Remove page numbers and headers or footers repeated on most pages."""

    def key(row: Row) -> str:
        return re.sub(r"\d+", "#", squash(row.text).casefold())

    edges = Counter(k for p in pages for k in {key(r) for r in (*p.rows[:2], *p.rows[-2:])})
    limit = max(2, 0.5 * len(pages))
    seen: set[str] = set()
    for page in pages:
        kept = []
        for i, row in enumerate(page.rows):
            margin = row.bottom < 0.09 * page.height or row.top > 0.91 * page.height
            if margin and _PAGE_NUMBER.match(row.text):
                continue
            at_edge = i < 2 or i >= len(page.rows) - 2
            repeated = len(pages) > 1 and at_edge and margin and edges[key(row)] >= limit
            if repeated and key(row) in seen:
                continue
            if repeated:
                seen.add(key(row))
                if row.top > 0.5 * page.height:
                    continue
            kept.append(row)
        page.rows = kept


def _body_size(pages: list[Page]) -> float:
    sizes: Counter[float] = Counter()
    for page in pages:
        for row in page.rows:
            sizes[row.size] += len(row.text)
    return sizes.most_common(1)[0][0] if sizes else 10.0


# --- reading order ---------------------------------------------------------------------------------


def _emit(page: Page, body: float, out: Builder, carried: Grid | None) -> Grid | None:
    """Write one page. Returns its last table when nothing follows it, so the next page can continue it."""
    blocks: list[tuple[float, list[Row] | Grid]] = [(g.top, g) for g in page.grids]
    limits = sorted((g.top, g.bottom) for g in page.grids)
    band: list[Row] = []
    floor = 0
    for row in page.rows:
        above = sum(bottom <= row.top + 1 for _, bottom in limits)
        if band and above != floor:
            blocks.append((band[0].top, band))
            band = []
        floor = above
        band.append(row)
    if band:
        blocks.append((band[0].top, band))
    blocks.sort(key=lambda b: b[0])
    last: Grid | None = None
    for position, (_, block) in enumerate(blocks):
        if isinstance(block, Grid):
            if position == 0 and carried is not None and _same_columns(carried, block):
                _continue_table(out, block)
            else:
                out.table(block.rows)
            last = block
        else:
            for column in _columns(block):
                _emit_rows(column, body, out, page.links)
            last = None
    return last


def _same_columns(a: Grid, b: Grid) -> bool:
    return len(a.edges) == len(b.edges) and all(abs(x - y) < 6 for x, y in zip(a.edges, b.edges, strict=True))


def _continue_table(out: Builder, grid: Grid) -> None:
    table = out.tables[-1]
    index = len(out.tables) - 1
    rows = [[c.strip() for c in r] for r in grid.rows if any(c.strip() for c in r)]
    if rows and rows[0] == table.rows[0]:
        rows = rows[1:]
    if not rows or any(len(r) != table.width for r in rows):
        out.table(grid.rows)
        return
    first = rows[0]
    if not first[0] and table.rows[-1][0] and any(c[:1].islower() for c in first):
        merged = [join_wrapped([a, b]) if a and b else a or b for a, b in zip(table.rows[-1], first, strict=True)]
        table.rows[-1] = merged
        out.lines[-1].cells, out.lines[-1].text = merged, row_text(merged)
        rows = rows[1:]
    for row in rows:
        table.rows.append(row)
        out.lines.append(Line(row_text(row), "row", cells=row, table=index))


def _columns(rows: list[Row], depth: int = 0) -> list[list[Row]]:
    """Split text set in two or more columns; aligned lists such as "Midterm    25%" stay together."""
    if len(rows) < 8 or depth > 2:
        return [rows]
    left, right = min(r.x0 for r in rows), max(r.x1 for r in rows)
    width = right - left
    starts = Counter(round(s.x0 / 4) for r in rows for s in r.spans if s.x0 > left + 0.25 * width)
    if not starts:
        return [rows]
    bucket, count = starts.most_common(1)[0]
    edge = bucket * 4 - 4
    if count < max(5, 0.3 * len(rows)):
        return [rows]
    lefts = [s for r in rows for s in r.spans if s.x1 <= edge]
    rights = [s for r in rows for s in r.spans if s.x0 >= edge]
    crossing = [r for r in rows if any(s.x0 < edge < s.x1 for s in r.spans)]
    if len(crossing) > 0.3 * len(rows) or len(lefts) < 4:
        return [rows]
    column_left = edge - left
    full_left = median(s.x1 - s.x0 for s in lefts) / max(1.0, column_left)
    full_right = median(s.x1 - s.x0 for s in rights) / max(1.0, right - edge)
    if full_left < 0.5 or full_right < 0.5 or right - edge < 90:
        return [rows]
    out: list[list[Row]] = []
    pending: tuple[list[Row], list[Row]] = ([], [])

    def flush() -> None:
        for side in pending:
            if side:
                out.extend(_columns(list(side), depth + 1))
                side.clear()

    for row in rows:
        if row in crossing:
            flush()
            out.append([row])
            continue
        for side, spans in ((0, [s for s in row.spans if s.x1 <= edge]), (1, [s for s in row.spans if s.x0 >= edge])):
            if spans:
                pending[side].append(Row(spans, row.top, row.bottom, row.size))
    flush()
    return out


def _emit_rows(rows: list[Row], body: float, out: Builder, links: list[tuple[float, float, float, str]]) -> None:
    right = max(r.x1 for r in rows)
    left = min(r.x0 for r in rows)
    i = 0
    paragraph: list[Row] = []

    def flush() -> None:
        if paragraph:
            _emit_paragraph(paragraph, body, out, links)
            paragraph.clear()

    while i < len(rows):
        end = _implicit_table(rows, i)
        if end:
            flush()
            out.table(_table_rows(rows[i:end]))
            i = end
            continue
        row = rows[i]
        if len(row.spans) > 1:
            flush()
            _emit_split_row(row, out)
        elif paragraph and _same_paragraph(paragraph, row, left, right, body):
            paragraph.append(row)
        else:
            flush()
            paragraph.append(row)
        i += 1
    flush()


def _emit_split_row(row: Row, out: Builder) -> None:
    parts: list[str] = []
    for span in row.spans:
        if parts and (parts[-1].endswith(":") or re.match(r"^[-–—:]\s", span.text)):
            parts[-1] += " " + span.text
        else:
            parts.append(span.text)
    for part in parts:
        out.add(plain_line(part))


def _same_paragraph(paragraph: list[Row], row: Row, left: float, right: float, body: float) -> bool:
    last = paragraph[-1]
    if row.top - last.bottom > 0.9 * last.size or abs(row.size - last.size) > 0.12 * last.size:
        return False
    if _new_item(row.text, last.text) or (row.bold != last.bold and _is_heading(last, body)):
        return False
    listed = BULLET.match(paragraph[0].text) is not None
    if listed and row.x0 < paragraph[0].x0 - 2:
        return False
    # Centred lines are as wide as the page allows, everything else starts at its own indent.
    centred = abs((last.x0 + last.x1) / 2 - (left + right) / 2) < 6 and last.x0 > left + 12
    return _wrapped(last, row, right - (left if centred else last.x0))


def _is_heading(row: Row, body: float) -> bool:
    text = row.text
    if len(text) > 110 or text.endswith((".", ";", ",")) or not re.search(r"[^\W\d_]{2}", text):
        return False
    return row.size >= 1.14 * body or row.bold


def _emit_paragraph(rows: list[Row], body: float, out: Builder, links: list[tuple[float, float, float, str]]) -> None:
    text = join_wrapped([r.text for r in rows])
    first = rows[0]
    line = plain_line(text)
    line.links += [
        (text, uri) for x0, top, bottom, uri in links
        if any(r.top - 2 <= (top + bottom) / 2 <= r.bottom + 2 and r.x0 - 2 <= x0 <= r.x1 for r in rows) and uri not in text
    ]  # fmt: skip
    if _is_heading(first, body) and len(text) <= 160 and (line.kind != "bullet" or line.number is not None) and all(
        r.bold or r.size >= 1.14 * body for r in rows
    ):
        line.kind = "heading"
        line.level = 1 if first.size >= 1.5 * body else (2 if first.size >= 1.14 * body else 3)
        line.text = line.text.rstrip(":")
    out.add(line)


# --- tables without lines --------------------------------------------------------------------------


def _implicit_table(rows: list[Row], start: int) -> int:
    """End of a run of rows whose parts line up in columns, or 0."""
    if len(rows[start].spans) < 2:
        return 0
    end = start
    while end < len(rows):
        row = rows[end]
        if end > start and row.top - rows[end - 1].bottom > 2.2 * row.size:
            break
        if len(row.spans) < 2 and not _continuation(rows[start:end], row):
            break
        end += 1
    split = [r for r in rows[start:end] if len(r.spans) > 1]
    if len(split) < 3:
        return 0
    anchors = _anchors(split)
    if anchors is None:
        return 0
    placed = sum(_column(anchors, s) is not None for r in split for s in r.spans)
    return end if placed >= 0.85 * sum(len(r.spans) for r in split) else 0


def _continuation(above: list[Row], row: Row) -> bool:
    """A wrapped cell: one piece of text below a later column of the previous row."""
    previous = next((r for r in reversed(above) if len(r.spans) > 1), None)
    if previous is None or row.top - above[-1].bottom > 0.7 * row.size:
        return False
    return any(s.x0 - 6 <= row.x0 <= s.x1 for s in previous.spans[1:])


def _anchors(rows: list[Row]) -> list[tuple[float, float]] | None:
    """Horizontal extent of every column, taken from the most typical rows."""
    width = Counter(len(r.spans) for r in rows).most_common(1)[0][0]
    typical = [r for r in rows if len(r.spans) == width]
    anchors = [(min(r.spans[i].x0 for r in typical), max(r.spans[i].x1 for r in typical)) for i in range(width)]
    if any(a[1] > b[0] + 3 for a, b in pairwise(anchors)):
        return None
    return anchors


def _column(anchors: list[tuple[float, float]], span: Span) -> int | None:
    overlaps = [min(span.x1, b) - max(span.x0, a) for a, b in anchors]
    best = max(range(len(anchors)), key=lambda i: overlaps[i])
    if overlaps[best] > 0:
        return best
    nearest = min(range(len(anchors)), key=lambda i: min(abs(anchors[i][0] - span.x0), abs(anchors[i][1] - span.x1)))
    a, b = anchors[nearest]
    return nearest if min(abs(a - span.x0), abs(b - span.x1)) < 14 else None


def _table_rows(rows: list[Row]) -> list[list[str]]:
    anchors = _anchors([r for r in rows if len(r.spans) > 1]) or []
    out: list[list[str]] = []
    for row in rows:
        cells = [""] * len(anchors)
        for span in row.spans:
            column = _column(anchors, span)
            column = column if column is not None else len(anchors) - 1
            cells[column] = squash(f"{cells[column]} {span.text}")
        filled = [i for i, c in enumerate(cells) if c]
        wrapped = not cells[0] and len(filled) == 1 and bool(out) and bool(out[-1][filled[0]])
        if wrapped or (out and not cells[0] and (len(cells) < 3 or not cells[1])):
            out[-1] = [join_wrapped([a, b]) if a and b else a or b for a, b in zip(out[-1], cells, strict=True)]
        else:
            out.append(cells)
    return out
