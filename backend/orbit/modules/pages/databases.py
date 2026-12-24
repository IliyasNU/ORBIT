"""Databases: property definitions, views, typed values and CSV. No database access here."""

from __future__ import annotations

import csv
import io
import math
import re
import uuid
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Annotated, Any, Literal, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from orbit.core.colors import PALETTE, Color
from orbit.core.errors import OrbitError
from orbit.modules.files.service import text_encoding

from .blocks import clean_json, safe_href

PropertyType = Literal["text", "number", "select", "multi_select", "date", "checkbox", "url"]
ViewType = Literal["table", "board", "list", "calendar"]
FilterOp = Literal[
    "is", "is_not", "contains", "not_contains", "empty", "not_empty", "gt", "gte", "lt", "lte"
]  # fmt: skip
SELECTS = ("select", "multi_select")
# Columns every row has besides its properties; views may sort and filter by them.
BUILT_IN = ("title", "created_at", "updated_at")

MAX_TEXT = 10_000
MAX_OPTIONS = 200
MAX_PROPERTIES = 60


def new_id() -> str:
    return uuid.uuid4().hex[:8]


CleanText = AfterValidator(lambda value: clean_json(value))
Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), CleanText]


class SelectOption(BaseModel):
    id: Key = Field(default_factory=new_id)
    name: Label
    color: Color = "slate"


class PropertyDef(BaseModel):
    id: Key = Field(default_factory=new_id)
    name: Label
    type: PropertyType = "text"
    options: list[SelectOption] = Field(default_factory=list, max_length=MAX_OPTIONS)

    @model_validator(mode="after")
    def _options(self) -> PropertyDef:
        if self.type not in SELECTS:
            self.options = []
        if len({o.id for o in self.options}) != len(self.options):
            raise ValueError("option ids must be unique")
        if self.id in BUILT_IN:
            raise ValueError("reserved property id")
        return self

    def option(self, id_: Any) -> SelectOption | None:
        return next((o for o in self.options if o.id == id_), None)


class DatabaseSchema(BaseModel):
    """Columns of a database, in display order. The title of a row is not among them."""

    properties: list[PropertyDef] = Field(default_factory=list, max_length=MAX_PROPERTIES)

    @model_validator(mode="after")
    def _unique(self) -> DatabaseSchema:
        if len({p.id for p in self.properties}) != len(self.properties):
            raise ValueError("property ids must be unique")
        return self

    def get(self, id_: str) -> PropertyDef | None:
        return next((p for p in self.properties if p.id == id_), None)


class ViewSort(BaseModel):
    prop: Key
    dir: Literal["asc", "desc"] = "asc"


class ViewFilter(BaseModel):
    prop: Key
    op: FilterOp
    value: str | float | bool | list[str] | None = None


class DatabaseView(BaseModel):
    """`group` is the column of a board (select or checkbox) or the date shown on a calendar.
    `prop` in sorts and filters may also be `title`, `created_at` or `updated_at`."""

    model_config = ConfigDict(extra="ignore")
    id: Key = Field(default_factory=new_id)
    name: Label
    type: ViewType = "table"
    group: Key | None = None
    sort: list[ViewSort] = Field(default_factory=list, max_length=10)
    filters: list[ViewFilter] = Field(default_factory=list, max_length=30)
    hidden: list[Key] = Field(default_factory=list, max_length=MAX_PROPERTIES)
    widths: dict[Key, Annotated[int, Field(ge=40, le=2000)]] = Field(default_factory=dict)


def load_schema(raw: Any) -> DatabaseSchema:
    """A stored schema; definitions that no longer validate are skipped instead of hiding the database."""
    try:
        return DatabaseSchema.model_validate(raw or {})
    except ValidationError:
        found: dict[str, PropertyDef] = {}
        for item in (raw.get("properties") if isinstance(raw, dict) else None) or []:
            try:
                prop = PropertyDef.model_validate(item)
            except ValidationError:
                continue
            found.setdefault(prop.id, prop)
        return DatabaseSchema(properties=list(found.values())[:MAX_PROPERTIES])


def load_views(raw: Any) -> list[DatabaseView]:
    views = []
    for item in raw if isinstance(raw, list) else []:
        try:
            views.append(DatabaseView.model_validate(item))
        except ValidationError:
            continue
    return views


# Groups that make sense for a view; a board of free text would have a column per row.
_GROUPABLE: dict[str, tuple[str, ...]] = {"board": ("select", "checkbox"), "calendar": ("date",)}
_GROUPABLE["table"] = _GROUPABLE["list"] = ("select", "checkbox")


def clean_views(views: list[DatabaseView], schema: DatabaseSchema, default_name: str) -> list[DatabaseView]:
    """Drop references to properties that no longer exist and make sure there is something to show."""
    types = {p.id: p.type for p in schema.properties}
    known = {*types, *BUILT_IN}
    out: list[DatabaseView] = []
    seen: set[str] = set()
    for view in views:
        if view.id in seen:
            raise OrbitError("invalid_view", status=422, view=view.id)
        seen.add(view.id)
        group = view.group if types.get(view.group or "") in _GROUPABLE[view.type] else None
        if group is None and view.type in ("board", "calendar"):
            group = next((p.id for p in schema.properties if p.type in _GROUPABLE[view.type]), None)
        out.append(
            view.model_copy(
                update={
                    "group": group,
                    "sort": [s for s in view.sort if s.prop in known],
                    "filters": [f for f in view.filters if f.prop in known],
                    "hidden": [p for p in dict.fromkeys(view.hidden) if p in types],
                    "widths": {k: v for k, v in view.widths.items() if k in known},
                }
            )
        )
    return out or [DatabaseView(name=default_name)]


# ---------------------------------------------------------------------------------------------------------
# Values


def check_values(schema: DatabaseSchema, values: dict[str, Any]) -> dict[str, Any]:
    """Validate values sent by a client. `None` means "clear"."""
    out: dict[str, Any] = {}
    for key, value in values.items():
        prop = schema.get(key)
        if prop is None:
            raise OrbitError("unknown_property", status=422, property=key)
        try:
            out[key] = _stored(prop, clean_json(value))
        except (ValueError, TypeError) as exc:
            raise OrbitError("invalid_value", status=422, property=key, type=prop.type) from exc
    return out


def _stored(prop: PropertyDef, value: Any) -> Any:
    """The form in which a value is kept, None when it is empty; raises ValueError when it does not fit."""
    if value is None or value == "" or value == []:
        return None
    match prop.type:
        case "checkbox":
            if not isinstance(value, bool):
                raise ValueError
            return value
        case "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError
            return value
        case "multi_select":
            if not isinstance(value, list) or any(prop.option(v) is None for v in value):
                raise ValueError
            return list(dict.fromkeys(value))
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        raise ValueError
    match prop.type:
        case "select":
            if prop.option(value) is None:
                raise ValueError
            return value
        case "date":
            return _iso(value)
        case "url":
            return _address(value)
    return value.strip() or None


def _iso(value: str) -> str:
    """`YYYY-MM-DD`, optionally with a wall-clock time `THH:MM`."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value).isoformat()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?", value):
        return datetime.fromisoformat(value).strftime("%Y-%m-%dT%H:%M")
    raise ValueError


def _address(value: str) -> str:
    value = value.strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^/", value):
        value = f"https://{value}"
    if len(value) > 2000 or not re.fullmatch(
        r"https?://[^\s/?#]+\S*|mailto:[^\s@]+@\S+|tel:\+?\d[\d() -]*|/(?!/)\S*", value
    ):
        raise ValueError
    if not (href := safe_href(value)):
        raise ValueError
    return href


_TRUE = {"да", "true", "yes", "y", "1", "x", "х", "✓", "✔", "✅", "+", "истина", "checked", "on"}
_FALSE = {"нет", "false", "no", "n", "0", "✗", "✘", "❌", "-", "–", "—", "ложь", "unchecked", "off"}
_MONTHS = {
    name: number
    for number, names in enumerate(
        ("янв jan", "фев feb", "мар mar", "апр apr", "мая май may", "июн jun", "июл jul", "авг aug", "сен sep",
         "окт oct", "ноя nov", "дек dec"), start=1)
    for name in names.split()
}  # fmt: skip


def parse_number(text: str, decimal: str = ",") -> float | int | None:
    """Numbers as people and spreadsheets write them: "1 234,50", "1,234.5", "85 %".

    `decimal` settles what "1,234" means: a fraction in Russian files, thousands in English ones."""
    text = re.sub(r"[\s\u00a0\u202f']", "", text).removesuffix("%").replace("−", "-")
    thousands = decimal == "." or "." in text or text.count(",") > 1
    if thousands and re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        text = text.replace(",", "")
    elif re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+,\d+", text):
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", ".")
    if len(text) > 40 or not re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d{1,3})?", text):
        return None
    number = float(text)
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() and abs(number) < 2**53 else number


def parse_date(text: str) -> str | None:
    """Unambiguous dates in the forms used in Russian and English files; day first when it is numeric."""
    text = " ".join(text.strip().rstrip("г.").split())
    clock = re.search(r"[T ,]+(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?$", text)
    day = text[: clock.start()] if clock else text
    parts: tuple[int, int, int] | None = None
    if m := re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", day):
        parts = int(m[1]), int(m[2]), int(m[3])
    elif m := re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})", day):
        first, second, year = int(m[1]), int(m[2]), int(m[3])
        year += 2000 if year < 100 else 0
        parts = (year, first, second) if second > 12 >= first else (year, second, first)
    elif m := re.fullmatch(r"(\d{1,2}) ([^\W\d_]{3,})\.?,? (\d{4})", day):
        parts = int(m[3]), _MONTHS.get(m[2][:3].lower(), 0), int(m[1])
    elif m := re.fullmatch(r"([^\W\d_]{3,})\.? (\d{1,2}),? (\d{4})", day):
        parts = int(m[3]), _MONTHS.get(m[1][:3].lower(), 0), int(m[2])
    try:
        value = date(*parts).isoformat() if parts else None
        return (
            f"{value}T{int(clock[1]):02}:{int(clock[2]):02}"
            if value and clock and int(clock[1]) < 24
            else value
        )
    except ValueError:
        return None


def format_number(value: float | int, decimal: str = ".") -> str:
    text = (
        str(int(value))
        if isinstance(value, float) and value.is_integer() and abs(value) < 1e15
        else repr(value)
    )
    return text.replace(".", decimal)


@dataclass(frozen=True)
class Style:
    """How values are written for people and spreadsheets of a locale."""

    yes: str = "yes"
    no: str = "no"
    decimal: str = "."
    delimiter: str = ","
    title: str = "Name"


STYLES = {
    "en": Style(),
    # Russian spreadsheets separate columns with semicolons, and would read "4.5" as the fourth of May.
    "ru": Style(yes="да", no="нет", decimal=",", delimiter=";", title="Название"),
}


def display(prop: PropertyDef, value: Any, style: Style = STYLES["en"]) -> str:
    """A stored value as text; the reverse of `parse_text`."""
    if value is None:
        return ""
    match prop.type:
        case "checkbox":
            return style.yes if value is True else style.no
        case "number":
            return format_number(value, style.decimal) if isinstance(value, (int, float)) else ""
        case "select":
            return option.name if (option := prop.option(value)) else ""
        case "multi_select":
            names = [o.name for v in value if (o := prop.option(v))] if isinstance(value, list) else []
            return _join_names(names)
        case "date":
            return str(value).replace("T", " ")
    return str(value)


def _join_names(names: list[str]) -> str:
    return ", ".join(
        '"{}"'.format(n.replace('"', '""')) if "," in n or n.startswith('"') else n for n in names
    )


def _split_names(text: str) -> list[str]:
    names = next(csv.reader([text], skipinitialspace=True), [])
    return list(dict.fromkeys(name.strip()[:100] for name in names if name.strip()))


def parse_text(prop: PropertyDef, text: str, style: Style = STYLES["ru"]) -> Any:
    """Read a value written as text, None when it does not fit. Unknown names become new options."""
    text = text.strip()
    if not text:
        return None
    match prop.type:
        case "text":
            return text[:MAX_TEXT]
        case "number":
            return parse_number(text, style.decimal)
        case "date":
            return parse_date(text)
        case "checkbox":
            word = text.casefold()
            return True if word in _TRUE else False if word in _FALSE else None
        case "select":
            return _option_id(prop, text[:100])
        case "multi_select":
            return [id_ for name in _split_names(text) if (id_ := _option_id(prop, name))] or None
        case "url":
            try:
                return _address(text) if "." in text or ":" in text else None
            except ValueError:
                return None


def _option_id(prop: PropertyDef, name: str) -> str | None:
    key = name.casefold()
    for option in prop.options:
        if option.name.casefold() == key:
            return option.id
    if len(prop.options) >= MAX_OPTIONS:
        return None
    prop.options.append(SelectOption(name=name, color=PALETTE[len(prop.options) % (len(PALETTE) - 1)]))
    return prop.options[-1].id


def convert(old: PropertyDef, new: PropertyDef, value: Any) -> Any:
    """Carry a value over to a changed property, None when nothing sensible is left of it."""
    if old.type == new.type and new.type not in SELECTS:
        return value
    if new.type in SELECTS and old.type in SELECTS:
        kept = [v for v in (value if isinstance(value, list) else [value]) if new.option(v)]
        if kept or old.type == new.type:
            return (kept or None) if new.type == "multi_select" else next(iter(kept), None)
    if old.type == "checkbox" and new.type == "number":
        return int(value is True)
    if old.type == "number" and new.type == "checkbox":
        return bool(value)
    return parse_text(new, display(old, value))


def row_text(schema: DatabaseSchema, values: dict[str, Any]) -> str:
    """Words of a row that search should find."""
    parts = (
        display(p, values.get(p.id))
        for p in schema.properties
        if p.type in ("text", "url", "select", "multi_select")
    )
    return "\n".join(part for part in parts if part)


# ---------------------------------------------------------------------------------------------------------
# CSV

MAX_IMPORT_ROWS = 5_000
_TITLE_NAMES = {"name", "title", "название", "имя", "заголовок", "наименование", "тема", "page", "страница"}
# A cell that starts like a formula would be executed by spreadsheet programs.
_FORMULA = re.compile(r"^'?[=+\-@\t\r]")


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]


@dataclass
class CsvPlan:
    """What a CSV file adds to a database."""

    schema: DatabaseSchema
    added: list[PropertyDef] = field(default_factory=list)
    rows: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    unread: int = 0  # cells whose text did not fit an existing property


def read_csv(data: bytes) -> Table:
    encoding = text_encoding(data, assume_text=True)
    if encoding is None:
        raise OrbitError("not_a_csv", status=422)
    text = data.decode("utf-8-sig" if encoding == "utf-8" else encoding, errors="replace")
    text = clean_json(text)
    # Excel marks an unusual separator in the first line.
    if m := re.match(r"sep=(.)\r?\n", text):
        delimiter, text = m[1], text[m.end() :]
    else:
        delimiter = _guess_delimiter(text)
    csv.field_size_limit(max(csv.field_size_limit(), len(text) + 1))
    try:
        lines = [
            row
            for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
            if any(map(str.strip, row))
        ]
    except csv.Error as exc:
        raise OrbitError("not_a_csv", status=422) from exc
    if not lines:
        raise OrbitError("empty_csv", status=422)
    if len(lines) - 1 > MAX_IMPORT_ROWS:
        raise OrbitError("too_many_rows", status=422, limit=MAX_IMPORT_ROWS)
    width = max(map(len, lines))
    if width > MAX_PROPERTIES + 1:
        raise OrbitError("too_many_columns", status=422, limit=MAX_PROPERTIES)
    header, *rows = ([cell.strip() for cell in row] + [""] * (width - len(row)) for row in lines)
    return Table(header, [[_unquote_formula(cell) for cell in row] for row in rows])


def _guess_delimiter(text: str) -> str:
    """The separator that splits the first lines into the same number of columns."""
    sample = text[:20_000]
    best, best_score = ",", (0.0, 0)
    for delimiter in ",;\t|":
        try:
            widths = [
                len(row) for row in csv.reader(io.StringIO(sample, newline=""), delimiter=delimiter) if row
            ][:20]
        except csv.Error:
            continue
        if widths and widths[0] > 1:
            score = (sum(w == widths[0] for w in widths) / len(widths), widths[0])
            if score > best_score:
                best, best_score = delimiter, score
    return best


def _unquote_formula(cell: str) -> str:
    return cell[1:] if cell.startswith("'") and _FORMULA.match(cell[1:]) else cell


def plan_import(table: Table, schema: DatabaseSchema, style: Style) -> CsvPlan:
    """Match columns with properties by name, create the missing ones and convert every cell."""
    schema = schema.model_copy(deep=True)
    plan = CsvPlan(schema)
    title_column = _title_column(table)
    by_name = {p.name.casefold(): p for p in reversed(schema.properties)}
    columns: list[tuple[int, PropertyDef]] = []
    for i, name in enumerate(table.header):
        values = [row[i] for row in table.rows if row[i]]
        if i == title_column or not (name or values):
            continue
        prop = by_name.pop(name.casefold(), None)
        if prop is None:
            if len(schema.properties) >= MAX_PROPERTIES:
                raise OrbitError("too_many_columns", status=422, limit=MAX_PROPERTIES)
            prop = PropertyDef(name=name[:100] or f"#{i + 1}", type=infer_type(values))
            schema.properties.append(prop)
            plan.added.append(prop)
        columns.append((i, prop))
    for row in table.rows:
        values = {}
        for i, prop in columns:
            if row[i]:
                values[prop.id] = parse_text(prop, row[i], style)
                plan.unread += values[prop.id] is None
        title = row[title_column] if title_column is not None else ""
        plan.rows.append((title[:300], {k: v for k, v in values.items() if v is not None}))
    return plan


def _title_column(table: Table) -> int | None:
    for i, name in enumerate(table.header):
        if name.casefold() in _TITLE_NAMES:
            return i
    for i in range(len(table.header)):
        values = [row[i] for row in table.rows if row[i]]
        if values and infer_type(values) in ("text", "select"):
            return i
    return 0 if table.header else None


def infer_type(values: list[str]) -> PropertyType:
    """The narrowest type that fits every value of a column."""
    values = [v.strip() for v in values if v.strip()]
    if not values:
        return "text"
    if all(
        v.casefold() in (_TRUE | _FALSE) - {"0", "1", "-", "–", "—", "+", "x", "х", "y", "n"} for v in values
    ):
        return "checkbox"
    # Codes, phones and card numbers look like numbers but lose meaning when treated as such.
    if all(parse_number(v) is not None and not re.match(r"^\+|^0\d|\d{16}", v) for v in values):
        return "number"
    if all(parse_date(v) for v in values):
        return "date"
    if all(re.match(r"^(?:https?://|www\.)\S+$", v, re.I) for v in values):
        return "url"
    if max(map(len, values)) <= 200:
        whole = Counter(v.casefold() for v in values)
        if len(values) >= 4 and _repeats(whole, len(values)):
            return "select"
        names = [name.casefold() for v in values for name in _split_names(v)]
        if len(names) >= max(4, 1.3 * len(values)) and _repeats(Counter(names), len(names)):
            return "multi_select"
    return "text"


def _repeats(counts: Counter[str], total: int) -> bool:
    return len(counts) <= min(20, total // 2) and max(map(len, counts)) <= 40


def write_csv(
    schema: DatabaseSchema,
    rows: Iterable[tuple[str, dict[str, Any]]],
    style: Style,
    delimiter: str | None = None,
) -> Iterator[bytes]:
    """CSV in chunks. Starts with a byte order mark, without which spreadsheets garble Cyrillic."""
    yield "\ufeff".encode()
    header = [style.title, *(p.name for p in schema.properties)]
    yield csv_line(header, delimiter or style.delimiter)
    for title, values in rows:
        cells = [title, *(display(p, values.get(p.id), style) for p in schema.properties)]
        yield csv_line(cells, delimiter or style.delimiter)


def csv_line(cells: Iterable[str], delimiter: str) -> bytes:
    buffer = io.StringIO()
    safe = ("'" + c if _FORMULA.match(c) and parse_number(c) is None else c for c in cells)
    csv.writer(buffer, delimiter=delimiter).writerow(safe)
    return buffer.getvalue().encode()


assert set(_GROUPABLE) == set(get_args(ViewType))
