"""Bytes of an uploaded file → `Extracted` document. Nothing here trusts the file."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from pathlib import PurePath
from typing import Any
from xml.etree import ElementTree

from orbit.core.errors import OrbitError
from orbit.nlp.text import clean, squash

from .document import Builder, Extracted, Line, read_text
from .equations import to_latex
from .pdf import read_pdf

MAX_CHARS = 400_000
MAX_ROWS = 3000
MAX_COLUMNS = 80
MAX_UNZIPPED = 300_000_000  # with pictures, which are not read
MAX_XML = 25_000_000  # takes twenty times its size in memory
MAX_RATIO = 250
MAX_NODES = 3000

SUPPORTED = ("pdf", "docx", "xlsx", "csv", "tsv", "ics", "md", "markdown", "txt", "opml", "json")


def extract(name: str, data: bytes) -> Extracted:
    """Read a file of any supported format or raise unreadable_file, scanned_pdf or unsupported_file."""
    if not data.strip():
        raise OrbitError("unreadable_file", status=422, reason="empty")
    kind = detect_format(name, data)
    if kind == "pdf":
        doc = read_pdf(data)
    elif kind in ("docx", "xlsx"):
        _check_archive(data)
        doc = _read_docx(data) if kind == "docx" else _read_xlsx(data)
    else:
        text = decode(data)
        if kind == "csv":
            doc = _read_csv(text)
        else:
            doc = read_source(text)
    doc.meta.setdefault("format", kind)
    if not doc.lines and "events" not in doc.meta:
        raise OrbitError("unreadable_file", status=422, reason="empty")
    if len(doc.text) > MAX_CHARS:
        raise OrbitError("unreadable_file", status=422, reason="too_long")
    return doc


def read_source(text: str) -> Extracted:
    """Read stored or pasted text; calendars, OPML and JSON are recognised by their content."""
    if len(text) > MAX_CHARS * 2:
        raise OrbitError("unreadable_file", status=422, reason="too_long")
    head = text.lstrip("\ufeff \r\n\t")[:300].casefold()
    if "begin:vcalendar" in head:
        return _read_ics(text)
    if head.startswith(("<?xml", "<opml")) and "<opml" in text[:2000].casefold():
        return _read_opml(text)
    if head.startswith(("{", "[")):
        doc = _read_json(text)
        if doc:
            return doc
    return read_text(text)


def detect_format(name: str, data: bytes) -> str:
    """Trust the content first: files are often renamed or saved with a wrong extension."""
    if data[:1024].lstrip().startswith(b"%PDF"):
        return "pdf"
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = z.namelist()
        except (zipfile.BadZipFile, OSError) as exc:
            raise OrbitError("unreadable_file", status=422, reason="damaged") from exc
        for prefix, kind in (("word/", "docx"), ("xl/", "xlsx")):
            if any(n.startswith(prefix) for n in names):
                return kind
        raise OrbitError("unsupported_file", status=422, format=_extension(name) or "zip")
    extension = _extension(name)
    if extension == "pdf" or extension in ("docx", "xlsx"):
        raise OrbitError("unreadable_file", status=422, reason="damaged")
    if extension and extension not in SUPPORTED and extension not in ("text", "log", "rst", "org", "ical"):
        raise OrbitError("unsupported_file", status=422, format=extension)
    if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise OrbitError("unsupported_file", status=422, format=extension or "binary")
    if extension in ("csv", "tsv"):
        return "csv"
    return extension or "txt"


def _extension(name: str) -> str:
    return PurePath(name).suffix.lower().lstrip(".")


def decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    # Old Windows text files. cp1251 and koi8-r share byte ranges; real Russian text is mostly lower case.
    options = [data.decode(codec, errors="replace") for codec in ("cp1251", "koi8-r", "cp866")]
    return max(options, key=lambda t: sum("а" <= c <= "я" for c in t) - 2 * sum(c in "\ufffd░▒▓│┤║" for c in t))


# --- Office archives -------------------------------------------------------------------------------


def _check_archive(data: bytes) -> None:
    """A small archive that unpacks into gigabytes would exhaust memory."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            total = sum(i.file_size for i in infos)
            xml = sum(i.file_size for i in infos if i.filename.lower().endswith((".xml", ".rels")))
            suspicious = any(i.file_size > 5_000_000 and i.file_size > MAX_RATIO * max(1, i.compress_size) for i in infos)
    except (zipfile.BadZipFile, OSError) as exc:
        raise OrbitError("unreadable_file", status=422, reason="damaged") from exc
    if total > MAX_UNZIPPED or xml > MAX_XML or suspicious or len(infos) > 5000:
        raise OrbitError("unreadable_file", status=422, reason="too_large")


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"  # grading formulas are often typed as equations


def _read_docx(data: bytes) -> Extracted:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
        reader = _DocxReader(document)
        reader.body(document.element.body)
        header = [squash(p.text) for s in document.sections[:1] for p in s.header.paragraphs if p.text.strip()]
    except OrbitError:
        raise
    except Exception as exc:
        raise OrbitError("unreadable_file", status=422, reason="damaged") from exc
    return reader.out.result(format="docx", header=header)


class _DocxReader:
    def __init__(self, document: Any):
        self.out = Builder()
        self.part = document.part
        self.styles = {s.style_id: (s.name or "").casefold() for s in document.styles}
        self.formats = _list_formats(document)
        self.counters: dict[tuple[str, int], int] = {}

    def body(self, element: Any) -> None:
        for child in element.iterchildren():
            if len(self.out.lines) > MAX_ROWS * 2:
                return
            if child.tag == W + "p":
                self.paragraph(child)
            elif child.tag == W + "tbl":
                self.table(child)
            elif child.tag in (W + "sdt", W + "customXml", W + "ins"):
                self.body(child.find(W + "sdtContent") if child.tag == W + "sdt" else child)

    def paragraph(self, p: Any) -> None:
        for box in p.iter(W + "txbxContent"):
            self.body(box)
        text, rich, links = self._text(p)
        if not text.strip():
            return
        level = self._heading_level(p)
        bold = self._bold(p)
        parts, riches = text.split("\n"), rich.split("\n")
        listed = self._list(p)
        for i, part in enumerate(parts):
            line = Line(squash(part), links=links if i == 0 else [], rich=squash(riches[i]) if rich and len(riches) == len(parts) else "")
            if not line.text:
                continue
            if level:
                line.kind, line.level = "heading", level
            elif listed and i == 0:
                line.kind, line.level, line.marker = "bullet", listed[0], listed[1]
            else:
                _recognise_marker(line)
                if bold and line.kind == "text" and len(line.text) <= 90 and not line.text.endswith((".", ";", ",")):
                    line.kind, line.level, line.text = "heading", 3, line.text.rstrip(":")
            self.out.add(line)

    def _text(self, p: Any) -> tuple[str, str, list[tuple[str, str]]]:
        """The text, the same with its equations as LaTeX (empty when there are none), and the links."""
        chunks: list[tuple[str, str]] = []
        links: list[tuple[str, str]] = []

        def put(text: str) -> None:
            # Next to a digit a dollar sign means money, so a formula keeps its distance.
            gap = " " if text[:1].isdigit() and chunks and chunks[-1][1] != chunks[-1][0] and chunks[-1][1].endswith("$") else ""
            chunks.append((text, gap + text))

        def walk(node: Any) -> None:
            for child in node.iterchildren():
                tag = child.tag
                if tag in (W + "t", _M + "t"):
                    put(child.text or "")
                elif tag == _M + "oMath":
                    start = len(chunks)
                    walk(child)
                    plain, latex = "".join(x for x, _ in chunks[start:]), to_latex(child)
                    fence = "$$" if node.tag == _M + "oMathPara" else "$"
                    before = next((x for _, x in reversed(chunks[:start]) if x), "")[-1:]
                    gap = " " if fence == "$" and before.isascii() and before.isalnum() else ""
                    chunks[start:] = [(plain, f"{gap}{fence}{latex}{fence}" if latex else plain)]
                elif tag == _M + "f":
                    for name, before, after in (("num", "(", ")/"), ("den", "", "")):
                        put(before)
                        if (piece := child.find(_M + name)) is not None:
                            walk(piece)
                        put(after)
                elif tag in (W + "tab", W + "ptab"):
                    put("\t")
                elif tag in (W + "br", W + "cr"):
                    put("\n")
                elif tag == W + "noBreakHyphen":
                    put("-")
                elif tag == W + "hyperlink":
                    begin = len(chunks)
                    walk(child)
                    url = self._target(child.get(_R_ID))
                    if url:
                        links.append((squash("".join(x for x, _ in chunks[begin:])), url))
                elif tag not in (W + "del", W + "txbxContent", W + "pPr", W + "rPr", W + "instrText"):
                    walk(child)

        walk(p)
        plain, rich = ("".join(part) for part in zip(*chunks, strict=True)) if chunks else ("", "")
        return clean(plain), clean(rich) if rich != plain else "", links

    def _target(self, rel_id: str | None) -> str:
        rel = self.part.rels.get(rel_id) if rel_id else None
        return rel.target_ref if rel is not None and rel.is_external else ""

    def _style(self, p: Any) -> str:
        node = p.find(f"{W}pPr/{W}pStyle")
        return self.styles.get(node.get(W + "val"), "") if node is not None else ""

    def _heading_level(self, p: Any) -> int:
        style = self._style(p)
        if style in ("title", "название"):
            return 1
        if m := re.match(r"(?:heading|заголовок)\s*(\d)", style):
            return min(int(m[1]) + 1, 6)
        outline = p.find(f"{W}pPr/{W}outlineLvl")
        return min(int(outline.get(W + "val", "9")) + 2, 6) if outline is not None and outline.get(W + "val") != "9" else 0

    def _bold(self, p: Any) -> bool:
        runs = [r for r in p.iter(W + "r") if "".join(t.text or "" for t in r.iter(W + "t")).strip()]

        def marked(r: Any) -> bool:
            b = r.find(f"{W}rPr/{W}b")
            return b is not None and b.get(W + "val") not in ("0", "false")

        return bool(runs) and all(marked(r) for r in runs)

    def _list(self, p: Any) -> tuple[int, str] | None:
        props = p.find(f"{W}pPr/{W}numPr")
        style = self._style(p)
        if props is None:
            if style.startswith(("list bullet", "маркированный список")):
                return int(style[-1]) - 1 if style[-1].isdigit() else 0, ""
            if not style.startswith(("list number", "нумерованный список")):
                return None
            number, level = style, 0
        else:
            number_node, level_node = props.find(W + "numId"), props.find(W + "ilvl")
            number = number_node.get(W + "val", "0") if number_node is not None else "0"
            level = int(level_node.get(W + "val", "0")) if level_node is not None else 0
            if number == "0":
                return None
        style_numbered = props is None or self.formats.get((number, level), "bullet") != "bullet"
        if not style_numbered:
            return level, ""
        for key in [k for k in self.counters if k[0] == number and k[1] > level]:
            del self.counters[key]
        self.counters[number, level] = self.counters.get((number, level), 0) + 1
        return level, f"{self.counters[number, level]}."

    # -- tables --

    def table(self, element: Any, title: str = "") -> None:
        """Merged cells repeat their text; tables inside cells follow the row that contains them."""
        rows: list[list[str]] = []
        nested: list[tuple[str, Any]] = []
        above: dict[int, str] = {}
        for tr in _children(element, "tr"):
            cells: list[str] = []
            offset = tr.find(f"{W}trPr/{W}gridBefore")
            cells += [""] * (int(offset.get(W + "val", "0")) if offset is not None else 0)
            for tc in _children(tr, "tc"):
                span = tc.find(f"{W}tcPr/{W}gridSpan")
                width = min(int(span.get(W + "val", "1")) if span is not None else 1, MAX_COLUMNS)
                merge = tc.find(f"{W}tcPr/{W}vMerge")
                continued = merge is not None and merge.get(W + "val") != "restart"
                text = above.get(len(cells), "") if continued else self._cell(tc)
                inner = [] if continued else list(_children(tc, "tbl"))
                label = next((c for c in reversed(cells) if c.strip()), "") or text
                nested += [(squash(label), t) for t in inner]
                for _ in range(width):
                    above[len(cells)] = text
                    cells.append(text)
            rows.append(cells)
            if nested:
                self.out.table(rows, title)
                for label, inner_table in nested:
                    self.table(inner_table, label)
                rows, nested, title = [], [], title
            if len(rows) > MAX_ROWS:
                break
        self.out.table(rows, title)

    def _cell(self, tc: Any) -> str:
        parts = []
        for p in _children(tc, "p"):
            text = self._text(p)[0].strip()
            listed = self._list(p) if text else None
            parts.append(f"{listed[1]} {text}" if listed and listed[1] else text)
        return "\n".join(re.sub(r"[ \t]+", " ", x) for x in parts if x)


def _children(element: Any, name: str) -> Iterator[Any]:
    """Direct children, looking through content controls and tracked insertions."""
    for child in element.iterchildren():
        if child.tag == W + name:
            yield child
        elif child.tag in (W + "sdt", W + "sdtContent", W + "customXml", W + "ins"):
            yield from _children(child, name)


def _list_formats(document: Any) -> dict[tuple[str, int], str]:
    try:
        root = document.part.numbering_part.element
    except (KeyError, NotImplementedError, AttributeError):
        return {}
    abstract: dict[str, dict[int, str]] = {}
    for node in root.iter(W + "abstractNum"):
        levels = {}
        for level in node.iter(W + "lvl"):
            fmt = level.find(W + "numFmt")
            levels[int(level.get(W + "ilvl", "0"))] = fmt.get(W + "val", "bullet") if fmt is not None else "bullet"
        abstract[node.get(W + "abstractNumId", "")] = levels
    out: dict[tuple[str, int], str] = {}
    for node in root.iter(W + "num"):
        ref = node.find(W + "abstractNumId")
        for level, fmt in abstract.get(ref.get(W + "val", "") if ref is not None else "", {}).items():
            out[node.get(W + "numId", ""), level] = fmt
    return out


def _recognise_marker(line: Line) -> None:
    from .document import plain_line

    typed = plain_line(line.text)
    if typed.kind == "bullet":
        line.kind, line.text, line.marker, line.done = "bullet", typed.text, typed.marker, typed.done
        line.rich = plain_line(line.rich).text if line.rich else ""


def _read_xlsx(data: bytes) -> Extracted:
    import openpyxl

    out = Builder()
    try:
        book = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
        budget = MAX_ROWS
        for sheet in book.worksheets:
            if sheet.sheet_state != "visible" or sheet.max_row is None:
                continue
            rows = _sheet_rows(sheet, budget)
            if not any(any(r) for r in rows):
                continue
            if len(book.worksheets) > 1 and not re.fullmatch(r"(?:sheet|лист|табл\w*)\s*\d*", sheet.title.strip(), re.IGNORECASE):
                out.add(Line(squash(clean(sheet.title)), "heading", 2))
            out.table(rows, clean(sheet.title))
            budget -= len(rows)
            if budget <= 0:
                break
    except Exception as exc:
        raise OrbitError("unreadable_file", status=422, reason="damaged") from exc
    return out.result(format="xlsx")


def _sheet_rows(sheet: Any, budget: int) -> list[list[str]]:
    height, width = min(sheet.max_row, budget), min(sheet.max_column, MAX_COLUMNS)
    rows = [
        [_value(c) for c in row] for row in sheet.iter_rows(min_row=1, max_row=height, min_col=1, max_col=width)
    ]
    for area in sheet.merged_cells.ranges:
        if area.min_row > height or area.min_col > width:
            continue
        text = rows[area.min_row - 1][area.min_col - 1]
        for r in range(area.min_row - 1, min(area.max_row, height)):
            for c in range(area.min_col - 1, min(area.max_col, width)):
                rows[r][c] = text
    return rows


def _value(cell: Any) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, datetime):
        return f"{value:%d.%m.%Y}" if value.time() == time() else f"{value:%d.%m.%Y %H:%M}"
    if isinstance(value, date):
        return f"{value:%d.%m.%Y}"
    if isinstance(value, time):
        return f"{value:%H:%M}"
    if isinstance(value, timedelta):
        minutes = int(value.total_seconds() // 60)
        return f"{minutes // 60:02}:{minutes % 60:02}"
    if isinstance(value, float | int) and not isinstance(value, bool):
        if "%" in (cell.number_format or ""):
            return f"{value * 100:g}%"
        return f"{value:g}" if abs(value) < 1e15 else str(value)
    return clean(str(value))


def _read_csv(text: str) -> Extracted:
    text = clean(text)
    lines = [x for x in text.split("\n") if x.strip()]
    sample = "\n".join(lines[:30])
    delimiter = max(";\t,|", key=lambda d: (min((x.count(d) for x in lines[:30]), default=0) > 0, sample.count(d)))
    out = Builder()
    try:
        rows = [r[:MAX_COLUMNS] for _, r in zip(range(MAX_ROWS), csv.reader(io.StringIO(text), delimiter=delimiter), strict=False)]
    except csv.Error as exc:
        raise OrbitError("unreadable_file", status=422, reason="damaged") from exc
    out.table(rows)
    return out.result(format="csv")


# --- calendars -------------------------------------------------------------------------------------


def _read_ics(text: str) -> Extracted:
    from icalendar import Calendar

    try:
        calendar = Calendar.from_ical(text)
    except Exception as exc:
        raise OrbitError("unreadable_file", status=422, reason="damaged") from exc
    events: list[dict[str, Any]] = []
    for item in calendar.walk("VEVENT"):
        if len(events) >= MAX_ROWS:
            break
        event = _ics_event(item)
        if event:
            events.append(event)
    out = Builder()
    for e in events:
        out.add(Line(f"{e['summary']} — {e['start']:%d.%m.%Y %H:%M}"))
    if not events:
        raise OrbitError("unreadable_file", status=422, reason="empty")
    name = squash(clean(str(calendar.get("X-WR-CALNAME", "") or "")))
    return Extracted(text, [], out.lines, {"format": "ics", "events": events, "calendar": name})


def _ics_event(item: Any) -> dict[str, Any] | None:
    try:
        start = item.decoded("dtstart")
        end = item.decoded("dtend") if "dtend" in item else None
        if end is None and "duration" in item:
            end = start + item.decoded("duration")
    except Exception:
        return None
    if str(item.get("status", "")).upper() == "CANCELLED" or "recurrence-id" in item:
        return None
    rule = item.get("rrule")
    excluded = []
    if "exdate" in item:
        raw = item["exdate"]
        for group in raw if isinstance(raw, list) else [raw]:
            excluded += [d.dt for d in group.dts]
    return {
        "summary": squash(clean(str(item.get("summary", "") or ""))),
        "start": start,
        "end": end,
        "rrule": {k.upper(): v if isinstance(v, list) else [v] for k, v in rule.items()} if rule else None,
        "exdates": excluded,
        "location": squash(clean(str(item.get("location", "") or ""))),
        "description": clean(str(item.get("description", "") or "")),
        "categories": squash(clean(str(item["categories"].to_ical().decode() if hasattr(item.get("categories"), "to_ical") else ""))),
        "uid": str(item.get("uid", "") or "")[:400],
    }


# --- outlines --------------------------------------------------------------------------------------


def _read_opml(text: str) -> Extracted:
    if re.search(r"<!(?:DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise OrbitError("unreadable_file", status=422, reason="unsafe")
    try:
        root = ElementTree.fromstring(text.encode())
    except ElementTree.ParseError as exc:
        raise OrbitError("unreadable_file", status=422, reason="damaged") from exc

    def convert(node: ElementTree.Element, depth: int) -> dict[str, Any]:
        data = {k.casefold(): v for k, v in node.attrib.items()}
        children = [convert(c, depth + 1) for c in node if c.tag.casefold().endswith("outline")] if depth < 12 else []
        done = data.get("_complete", data.get("checked", data.get("_status", ""))).casefold() in ("true", "yes", "checked", "1")
        return {
            "title": data.get("text") or data.get("title") or "",
            "note": data.get("_note") or data.get("description") or "",
            "url": data.get("url") or data.get("htmlurl") or data.get("xmlurl") or "",
            "done": done,
            "children": children,
        }

    head = root.find("head/title")
    title = (head.text or "") if head is not None else ""
    nodes = [convert(n, 0) for n in root.findall("body/outline")]
    if len(nodes) == 1 and nodes[0]["children"] and (not title or squash(title) == squash(nodes[0]["title"])):
        title, nodes = nodes[0]["title"], nodes[0]["children"]
    return _outline(title, "", nodes, "opml")


_TITLE_KEYS = ("title", "name", "label", "text", "topic", "summary")
_CHILD_KEYS = (
    "stages", "phases", "milestones", "sections", "modules", "levels", "weeks", "steps", "tasks", "items", "topics",
    "lessons", "children", "nodes", "subtopics", "subtasks", "этапы", "шаги", "задачи",
)  # fmt: skip
_NOTE_KEYS = ("description", "notes", "note", "summary", "goal", "content", "details")


def _read_json(text: str) -> Extracted | None:
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if isinstance(data, dict) and isinstance(data.get("roadmap"), dict):
        data = data["roadmap"]
    if isinstance(data, dict) and isinstance(data.get("nodes"), list) and isinstance(data.get("edges"), list):
        nodes = _graph_nodes(data)
        title = data.get("title")
        title = title.get("page") if isinstance(title, dict) else title
        return _outline(str(title or ""), "", nodes, "json") if nodes else None
    root = _json_node({"children": data} if isinstance(data, list) else data, 0) if isinstance(data, dict | list) else None
    if root is None or not root["children"]:
        return None
    return _outline(root["title"], root["note"], root["children"], "json", _json_facts(data))


def _json_node(data: Any, depth: int) -> dict[str, Any] | None:
    if isinstance(data, str | int | float):
        return {"title": str(data), "note": "", "url": "", "done": None, "children": [], "links": []}
    if not isinstance(data, dict) or depth > 10:
        return None
    lower = {str(k).casefold(): v for k, v in data.items()}
    title = next((lower[k] for k in _TITLE_KEYS if isinstance(lower.get(k), str) and lower[k].strip()), "")
    note = next((lower[k] for k in _NOTE_KEYS if isinstance(lower.get(k), str) and lower[k] != title), "")
    children: list[dict[str, Any]] = []
    for key in _CHILD_KEYS:
        if isinstance(lower.get(key), list):
            children += [c for x in lower[key] if (c := _json_node(x, depth + 1))]
    links = []
    for key in ("resources", "links", "materials", "ресурсы"):
        for r in lower.get(key) or [] if isinstance(lower.get(key), list) else []:
            if isinstance(r, str):
                links.append((r, r if r.startswith("http") else ""))
            elif isinstance(r, dict):
                links.append((str(r.get("title") or r.get("name") or r.get("url") or ""), str(r.get("url") or r.get("link") or "")))
    status = str(lower.get("status", "")).casefold()
    done = lower.get("done", lower.get("completed", status in ("done", "completed", "готово") if status else None))
    extras = [
        f"{label} {lower[key]}{unit}"
        for key, label, unit in (
            ("hours", "", " ч"), ("estimate_hours", "", " ч"), ("minutes", "", " мин"), ("estimate_min", "", " мин"),
            ("duration", "", ""), ("estimate", "", ""), ("due", "до", ""), ("due_date", "до", ""), ("deadline", "до", ""),
        )
        if isinstance(lower.get(key), str | int | float) and str(lower[key]).strip()
    ]  # fmt: skip
    if extras and title:
        title = f"{title} ({', '.join(squash(x) for x in extras)})"
    url = lower.get("url") if isinstance(lower.get("url"), str) else ""
    return {"title": title, "note": note, "url": url, "done": None if done is None else bool(done), "children": children, "links": links}


def _json_facts(data: Any) -> list[str]:
    """Top-level planning facts, written as lines the outline parser understands."""
    facts = []
    for key, value in data.items() if isinstance(data, dict) else []:
        name = str(key).casefold()
        if name in ("hours_per_week", "weekly_hours"):
            facts.append(f"{value} hours per week")
        elif name in ("target_date", "deadline", "due_date", "release_date"):
            facts.append(f"Target date: {value}")
    return facts


def _graph_nodes(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Diagrams exported as nodes and edges: topics become stages, the nodes they point to become steps."""
    nodes: dict[str, dict[str, Any]] = {}
    for n in data["nodes"][:MAX_NODES]:
        if not isinstance(n, dict):
            continue
        body = n.get("data") if isinstance(n.get("data"), dict) else n
        label = str(body.get("label") or n.get("label") or "").strip()
        kind = str(n.get("type") or "topic")
        if label and kind in ("topic", "subtopic", "milestone", "task", "default", "checklist-item", "todo"):
            position = n.get("position") if isinstance(n.get("position"), dict) else {}
            nodes[str(n.get("id"))] = {
                "title": label, "note": "", "url": "", "done": None, "children": [], "links": [], "topic": kind != "subtopic",
                "order": (float(position.get("y") or 0), float(position.get("x") or 0)),
            }  # fmt: skip
    attached: set[str] = set()
    for e in data["edges"][: MAX_NODES * 2]:
        source, target = str(e.get("source")), str(e.get("target"))
        if source in nodes and target in nodes and nodes[source]["topic"] and not nodes[target]["topic"] and target not in attached:
            nodes[source]["children"].append(nodes[target])
            attached.add(target)
    roots = sorted((n for i, n in nodes.items() if i not in attached), key=lambda n: n["order"])
    return roots


def _outline(title: str, note: str, nodes: list[dict[str, Any]], kind: str, facts: list[str] | None = None) -> Extracted:
    """Write a tree as headings and nested lists, so that one parser handles every outline."""
    out = Builder()
    if title:
        out.add(Line(squash(clean(title)), "heading", 1))
    for text in [note, *(facts or [])]:
        out.add(Line(squash(clean(text))))
    grouped = any(n["children"] for n in nodes)

    def bullet(node: dict[str, Any], level: int) -> None:
        if len(out.lines) > MAX_NODES * 2:
            return
        name = squash(clean(node["title"]))
        if name:
            out.add(Line(name, "bullet", level, done=node["done"], links=[(name, node["url"])] if node["url"] else []))
        for link_title, url in node.get("links", []):
            link_title = squash(clean(link_title))
            out.add(Line(link_title, "bullet", level + 1, links=[(link_title, url)] if url else []))
        if node["note"]:
            out.add(Line(squash(clean(node["note"])), "bullet", level + 1))
        for child in node["children"]:
            bullet(child, level + 1)

    for node in nodes:
        if grouped and node["title"]:
            out.add(Line(squash(clean(node["title"])), "heading", 2))
            if node["note"]:
                out.add(Line(squash(clean(node["note"]))))
            for link_title, url in node.get("links", []):
                out.add(Line(squash(clean(link_title)), "bullet", 0, links=[(squash(clean(link_title)), url)] if url else []))
            for child in node["children"]:
                bullet(child, 0)
        else:
            bullet(node, 0)
    return out.result(format=kind)
