"""Markdown ⇄ block documents. Pure functions: no database, no network.

Documents have the exact JSON shape the block editor produces, so converted pages open without migration.
Input from the editor, imports and the assistant is not trusted to be well-formed: nothing here raises on
unknown block types or malformed nodes, they degrade to whatever text they contain.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
import uuid
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

Block = dict[str, Any]
Inline = dict[str, Any]

MAX_DEPTH = 40
UUID_RE = r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"

_TEXT_PROPS = {"backgroundColor": "default", "textColor": "default", "textAlignment": "left"}
_DEFAULT_PROPS: dict[str, dict[str, Any]] = {
    "paragraph": _TEXT_PROPS,
    "heading": {**_TEXT_PROPS, "level": 1},
    "bulletListItem": _TEXT_PROPS,
    "numberedListItem": _TEXT_PROPS,
    "checkListItem": {**_TEXT_PROPS, "checked": False},
    "toggleListItem": _TEXT_PROPS,
    "quote": {"backgroundColor": "default", "textColor": "default"},
    "codeBlock": {"language": "text"},
    "table": {"textColor": "default"},
    "image": {"textAlignment": "left", "backgroundColor": "default", "name": "", "url": "", "caption": ""},
    "file": {"backgroundColor": "default", "name": "", "url": "", "caption": ""},
    "callout": {"tone": "info", "icon": ""},
    "taskView": {"scope": "all", "scopeId": "", "filter": "open"},
    "pageLink": {"pageId": "", "title": ""},
}
_CELL_PROPS = {"colspan": 1, "rowspan": 1, **_TEXT_PROPS}
_CONTENTLESS = {"divider", "image", "file", "video", "audio", "taskView", "pageLink", "pageBreak"}
_LIST_ITEMS = {"bulletListItem", "checkListItem", "toggleListItem", "numberedListItem"}

# Callouts travel as the alert syntax that common Markdown tools already render.
_TONE_TO_ALERT = {"info": "NOTE", "tip": "TIP", "warning": "WARNING"}
_ALERT_TO_TONE = {
    "note": "info", "info": "info", "important": "info", "tip": "tip", "hint": "tip", "success": "tip",
    "warning": "warning", "caution": "warning", "danger": "warning", "attention": "warning",
}  # fmt: skip


def make_block(
    type_: str, content: Any = None, *, children: list[Block] | None = None, **props: Any
) -> Block:
    """A complete block with the defaults the editor would fill in. `content` may be plain text."""
    out: Block = {"id": str(uuid.uuid4()), "type": type_, "props": {**_DEFAULT_PROPS.get(type_, {}), **props}}
    if type_ not in _CONTENTLESS:
        if isinstance(content, str):
            content = [_text(content)] if content else []
        out["content"] = content if content is not None else []
    out["children"] = children or []
    return out


def _text(value: str, styles: dict[str, Any] | None = None) -> Inline:
    return {"type": "text", "text": value, "styles": styles or {}}


# ---------------------------------------------------------------------------------------------------------
# Reading documents


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def iter_blocks(blocks: Any, _depth: int = 0) -> Iterator[Block]:
    """Every block of a document in reading order, including nested ones."""
    if _depth > MAX_DEPTH:
        return
    for block in _list(blocks):
        if isinstance(block, dict):
            yield block
            yield from iter_blocks(block.get("children"), _depth + 1)


def _table_rows(content: Any) -> list[list[tuple[Any, dict[str, Any]]]]:
    """Cells as (inline content, props); accepts both the short and the full cell form."""
    rows = []
    for row in _list(_dict(content).get("rows")):
        cells: list[tuple[Any, dict[str, Any]]] = []
        for cell in _list(_dict(row).get("cells")):
            if isinstance(cell, dict) and "content" in cell and cell.get("type") != "text":
                cells.append((cell["content"], _dict(cell.get("props"))))
            else:
                cells.append(([cell] if isinstance(cell, dict) else cell, {}))
        rows.append(cells)
    return rows


def inline_text(content: Any, _depth: int = 0) -> str:
    """Plain text of inline content in any of its accepted forms."""
    if isinstance(content, str):
        return content
    if _depth > MAX_DEPTH:
        return ""
    if isinstance(content, dict):
        if isinstance(content.get("rows"), list):
            rows = ([inline_text(c, _depth + 1) for c, _ in row] for row in _table_rows(content))
            return "\n".join(" | ".join(cells) for cells in rows)
        if isinstance(content.get("text"), str):
            return content["text"]
        if content.get("content") is not None:
            return inline_text(content["content"], _depth + 1)
        props = _dict(content.get("props"))
        return next(
            (props[k] for k in ("title", "name", "label", "text") if isinstance(props.get(k), str)), ""
        )
    return "".join(inline_text(item, _depth + 1) for item in _list(content))


def block_text(block: Block) -> str:
    """Text of one block without its children."""
    own = inline_text(block.get("content"))
    if own:
        return own
    props = _dict(block.get("props"))
    parts = [_str(props.get(k)).strip() for k in ("title", "name", "caption")]
    return " — ".join(dict.fromkeys(p for p in parts if p))


def blocks_to_text(blocks: Any) -> str:
    """Plain text for search, previews and the assistant: one line per block."""
    lines = (block_text(b).strip() for b in iter_blocks(blocks))
    return "\n".join(line for line in lines if line)


PAGE_HREF = re.compile(rf"^(?:https?://[^/\s]+)?/p/({UUID_RE})(?:[/?#]|$)")
FILE_HREF = re.compile(rf"^(?:https?://[^/\s]+)?/api/files/({UUID_RE})(?:[/?#]|$)")


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _hrefs(content: Any, _depth: int = 0) -> Iterator[str]:
    if _depth > MAX_DEPTH:
        return
    if isinstance(content, dict):
        if isinstance(content.get("href"), str):
            yield content["href"]
        for key in ("content", "rows", "cells"):
            yield from _hrefs(content.get(key), _depth + 1)
    else:
        for item in _list(content):
            yield from _hrefs(item, _depth + 1)


def linked_pages(blocks: Any) -> list[uuid.UUID]:
    """Pages a document refers to, in order of appearance, through link blocks and ordinary links."""
    found: dict[uuid.UUID, None] = {}
    for block in iter_blocks(blocks):
        if block.get("type") == "pageLink" and (id_ := _uuid(_dict(block.get("props")).get("pageId"))):
            found[id_] = None
        for href in _hrefs(block.get("content")):
            if m := PAGE_HREF.match(href):
                found[uuid.UUID(m[1])] = None
    return list(found)


def linked_files(blocks: Any) -> list[uuid.UUID]:
    """Uploaded files a document shows or links to, in order of appearance."""
    found: dict[uuid.UUID, None] = {}
    for block in iter_blocks(blocks):
        for href in (_str(_dict(block.get("props")).get("url")), *_hrefs(block.get("content"))):
            if m := FILE_HREF.match(href):
                found[uuid.UUID(m[1])] = None
    return list(found)


_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def clean_json(value: Any) -> Any:
    """Drop characters PostgreSQL cannot store: NUL and halves of surrogate pairs, which editors produce
    when an emoji is cut in the middle."""
    if isinstance(value, str):
        return _UNSTORABLE.sub("", value)
    if isinstance(value, dict):
        return {_UNSTORABLE.sub("", str(k)): clean_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_json(v) for v in value]
    return value


_ANY_UUID = re.compile(UUID_RE)


def rewrite_ids(value: Any, mapping: Mapping[str, str]) -> Any:
    """Replace ids of copied rows wherever they occur in a JSON document, including inside addresses."""
    if isinstance(value, str):
        return _ANY_UUID.sub(lambda m: mapping.get(m[0].lower(), m[0]), value) if len(value) >= 36 else value
    if isinstance(value, dict):
        return {rewrite_ids(k, mapping): rewrite_ids(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [rewrite_ids(v, mapping) for v in value]
    return value


def with_new_ids(blocks: Any, _depth: int = 0) -> list[Block]:
    """A deep copy whose blocks have fresh ids; two pages must never share block ids."""
    if _depth > MAX_DEPTH:
        return []
    out = []
    for block in _list(blocks):
        if isinstance(block, dict):
            copy = json.loads(json.dumps({k: v for k, v in block.items() if k != "children"}))
            out.append(
                {**copy, "id": str(uuid.uuid4()), "children": with_new_ids(block.get("children"), _depth + 1)}
            )
    return out


# ---------------------------------------------------------------------------------------------------------
# Markdown → blocks: inline level

_PUNCT = frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
_STYLES = ("bold", "italic", "strike", "underline", "code")
_STYLE_TAGS = {
    "b": "bold", "strong": "bold", "i": "italic", "em": "italic", "s": "strike", "del": "strike",
    "strike": "strike", "u": "underline", "ins": "underline", "code": "code", "kbd": "code",
}  # fmt: skip
# Tags that only wrap text are dropped; anything else in angle brackets is more likely to be text ("List<T>").
_WRAPPER_TAGS = frozenset(
    [
        "a",
        "abbr",
        "article",
        "big",
        "center",
        "details",
        "div",
        "font",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "main",
        "mark",
        "ol",
        "p",
        "picture",
        "section",
        "small",
        "source",
        "span",
        "sub",
        "summary",
        "sup",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "ul",
    ]
)
_SPECIAL = re.compile(r"[\\`*_~\[\]!<&$\n]|(?<![\w/])(?:https?://|www\.)(?=[^\s<>\\`])")
_AUTOLINK = re.compile(r"<([a-zA-Z][a-zA-Z0-9+.-]{1,31}:[^\s<>]*|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)>")
_BARE_URL = re.compile(r"(?<![\w/])(?:https?://|www\.)[^\s<>\\`]+")
_BRACKET_PAIR = re.compile(r"[^\[\]]*\][(\[]")
_TAG = re.compile(
    r"<(/?)([a-zA-Z][a-zA-Z0-9]*)((?:\s+[\w:-]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?)*)\s*/?>"
)
_ATTR = re.compile(r"([\w:-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'=<>`]+))")
_ENTITY = re.compile(r"&(?:#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[a-zA-Z][a-zA-Z0-9]{1,31});")
_MATH = re.compile(r"\$\$[^$]+\$\$|(?<![0-9A-Za-z])\$(?=[^\s$])[^$\n]*(?<=[^\s$])\$(?!\d)")
_DESTINATION = re.compile(
    r"\(\s*(?:<([^<>\n]*)>|((?:[^\s()\\<]|\\.|\((?:[^\s()\\]|\\.)*\))(?:[^\s()\\]|\\.|\((?:[^\s()\\]|\\.)*\))*)?)"
    r"(?:\s+(?:\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'|\(((?:[^()\\]|\\.)*)\)))?\s*\)",
    re.S,
)
_LABEL = re.compile(r"\[([^\[\]]*)\]")
_BACKSLASH = re.compile(r"\\([!-/:-@\[-`{-~])")
_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
_SAFE_SCHEMES = ("http:", "https:", "mailto:", "tel:")


@dataclass(slots=True)
class _Token:
    kind: str = "text"  # text|code|delim|link|image|tag
    text: str = ""
    # Delimiter runs of * _ ~~
    char: str = ""
    count: int = 0
    size: int = 0
    opens: bool = False
    closes: bool = False
    active: bool = True
    # Styles that end before / start after this token
    ends: list[str] = field(default_factory=list)
    starts: list[str] = field(default_factory=list)
    href: str = ""
    items: list[Inline] = field(default_factory=list)


def safe_href(url: str) -> str:
    """The address if it is safe to put into a document, otherwise an empty string."""
    url = "".join(ch for ch in url.strip() if ch == " " or (ch.isprintable() and not ch.isspace()))
    url = url.translate({32: "%20", 92: "%5C", 60: "%3C", 62: "%3E"})
    if m := _SCHEME.match(url):
        return url if m[0].lower() in _SAFE_SCHEMES else ""
    return url


def _address_href(address: str) -> str:
    return safe_href(address if address[:4].lower() == "http" else f"https://{address}")


def _safe_image(url: str) -> str:
    return url if re.match(r"^data:image/(?:png|jpeg|gif|webp);base64,", url) else safe_href(url)


def _is_punct(ch: str) -> bool:
    return unicodedata.category(ch)[0] in "PS"


def _unescape(value: str) -> str:
    # Only entities with a semicolon: "&copy=1" in an address is a parameter, not a copyright sign.
    return _ENTITY.sub(lambda m: html.unescape(m[0]), _BACKSLASH.sub(r"\1", value))


def _trim_url(url: str) -> str:
    """Punctuation that ends a sentence is not part of the address before it."""
    while url:
        if (
            url[-1] in "?!.,:;*_~'\"»”…"
            or (url[-1] == ")" and url.count(")") > url.count("("))
            or url[-1] in "]}"
        ):
            url = url[:-1]
        else:
            break
    return url


def _parse_inline(src: str, refs: dict[str, str]) -> list[Inline]:
    """Inline content of one block. Besides text and links the result may hold `image` items."""
    src = src.strip(" \t\n")
    tokens: list[_Token] = []
    buf: list[str] = []
    brackets: list[list[Any]] = []  # [token index, start of the label, is image, may still become a link]
    open_tags: dict[str, list[_Token]] = defaultdict(list)
    ticks: dict[int, list[int]] | None = None
    pos, end = 0, len(src)

    def add(token: _Token) -> None:
        if buf:
            tokens.append(_Token(text="".join(buf)))
            buf.clear()
        tokens.append(token)

    while pos < end:
        m = _SPECIAL.search(src, pos)
        if m is None:
            buf.append(src[pos:])
            break
        if m.start() > pos:
            buf.append(src[pos : m.start()])
        pos = m.start()
        ch = src[pos]

        if ch == "\n" or src.startswith("\\\n", pos):
            if buf:
                buf[-1] = buf[-1].rstrip(" ")
            buf.append("\n")
            pos += 1 if ch == "\n" else 2
            while pos < end and src[pos] in " \t":
                pos += 1

        elif ch == "\\":
            literal = src[pos + 1 : pos + 2]
            buf.append(literal if literal in _PUNCT and literal else "\\")
            pos += 2 if literal in _PUNCT and literal else 1

        elif ch == "`":
            if ticks is None:
                ticks = defaultdict(list)
                for run in re.finditer(r"`+", src):
                    ticks[len(run[0])].append(run.start())
            size = len(re.compile(r"`+").match(src, pos)[0])
            after = bisect_right(ticks[size], pos)
            if after < len(ticks[size]):
                close = ticks[size][after]
                code = src[pos + size : close].replace("\n", " ")
                if len(code) > 2 and code[0] == code[-1] == " " and code.strip():
                    code = code[1:-1]
                add(_Token("code", code))
                pos = close + size
            else:
                buf.append("`" * size)
                pos += size

        elif ch in "*_~":
            stop = pos
            while stop < end and src[stop] == ch:
                stop += 1
            before = src[pos - 1] if pos else " "
            after_ch = src[stop] if stop < end else " "
            left = not after_ch.isspace() and (
                not _is_punct(after_ch) or before.isspace() or _is_punct(before)
            )
            right = not before.isspace() and (
                not _is_punct(before) or after_ch.isspace() or _is_punct(after_ch)
            )
            opens = left and (ch != "_" or not right or _is_punct(before))
            closes = right and (ch != "_" or not left or _is_punct(after_ch))
            # A single tilde usually means "about", so only the double one strikes text out.
            if (opens or closes) and (ch != "~" or stop - pos == 2):
                size = stop - pos
                add(_Token("delim", char=ch, count=size, size=size, opens=opens, closes=closes))
            else:
                buf.append(src[pos:stop])
            pos = stop

        elif ch == "[" or src.startswith("![", pos):
            image = ch == "!"
            add(_Token(text="![" if image else "["))
            pos += 2 if image else 1
            brackets.append([len(tokens) - 1, pos, image, True])

        elif ch == "]":
            target = None
            if brackets:
                start, label, image, usable = brackets.pop()
                if usable or image:
                    target = _link_target(src, pos + 1, src[label:pos], refs)
            if target is None:
                buf.append("]")
                pos += 1
                continue
            url, title, pos = target
            add(_Token())
            inner = _resolve(tokens[start + 1 :])
            del tokens[start:]
            if image:
                tokens.append(_image_token(url, inline_text(inner), title))
                continue
            for bracket in brackets:  # links do not nest
                bracket[3] = bracket[3] and bracket[2]
            images = [i for i in inner if i["type"] == "image"]
            texts = [i for item in inner for i in (item["content"] if item["type"] == "link" else [item])]
            texts = [i for i in texts if i["type"] == "text"]
            href = safe_href(url)
            if images and not inline_text(texts).strip():
                tokens.extend(_Token("image", items=[i]) for i in images)
            elif href:
                tokens.append(_Token("link", href=href, items=texts or [_text(href)]))
            else:
                tokens.append(_Token("tag", items=texts))

        elif ch == "<":
            if m := _AUTOLINK.match(src, pos):
                address = m[1]
                href = safe_href(address if _SCHEME.match(address) else f"mailto:{address}")
                add(_Token("link", href=href, items=[_text(address)]) if href else _Token(text=address))
                pos = m.end()
            elif src.startswith("<!--", pos) and (stop := src.find("-->", pos + 4)) >= 0:
                pos = stop + 3
            elif (m := _TAG.match(src, pos)) and _known_tag(m[2].lower()):
                name = m[2].lower()
                pos = m.end()
                if name == "br":
                    buf.append("\n")
                elif name == "img":
                    attrs = {
                        a[1].lower(): html.unescape(a[2] or a[3] or a[4] or "") for a in _ATTR.finditer(m[3])
                    }
                    add(_image_token(attrs.get("src", ""), attrs.get("alt", ""), attrs.get("title", "")))
                elif style := _STYLE_TAGS.get(name):
                    token = _Token("tag")
                    add(token)
                    if not m[1]:
                        open_tags[style].append(token)
                    elif open_tags[style]:
                        open_tags[style].pop().starts.append(style)
                        token.ends.append(style)
            else:
                buf.append("<")
                pos += 1

        elif ch == "&":
            m = _ENTITY.match(src, pos)
            buf.append(html.unescape(m[0]).replace("\xa0", " ") if m else "&")
            pos = m.end() if m else pos + 1

        elif ch == "$":
            # Formulas are kept verbatim: their underscores and asterisks are not emphasis.
            m = _MATH.match(src, pos)
            buf.append(m[0] if m else "$")
            pos = m.end() if m else pos + 1

        elif m := _BARE_URL.match(src, pos):
            address = _trim_url(m[0].split("]")[0] if brackets else m[0])
            if _BARE_URL.fullmatch(address):
                add(_Token("link", href=_address_href(address), items=[_text(address)]))
            else:
                buf.append(address)
            pos += len(address)

        else:
            buf.append(ch)
            pos += 1

    add(_Token())
    return _resolve(tokens)


def _known_tag(name: str) -> bool:
    return name in ("br", "img") or name in _STYLE_TAGS or name in _WRAPPER_TAGS


def _image_token(url: str, alt: str, title: str) -> _Token:
    if url := _safe_image(url):
        return _Token(
            "image", items=[{"type": "image", "url": url, "name": alt.strip(), "caption": title.strip()}]
        )
    return _Token(text=alt)


def _link_target(src: str, pos: int, label: str, refs: dict[str, str]) -> tuple[str, str, int] | None:
    """Resolve what follows a closing bracket: `(url "title")`, `[reference]` or a bare reference."""
    if m := _DESTINATION.match(src, pos) if src.startswith("(", pos) else None:
        return _unescape(m[1] or m[2] or ""), _unescape(m[3] or m[4] or m[5] or ""), m.end()
    if refs:
        if m := _LABEL.match(src, pos):
            if url := refs.get(_ref_key(m[1] or label)):
                return url, "", m.end()
        elif url := refs.get(_ref_key(label)):
            return url, "", pos
    return None


def _ref_key(label: str) -> str:
    return " ".join(label.casefold().split())


def _resolve(tokens: list[_Token]) -> list[Inline]:
    """Pair emphasis delimiters (CommonMark rules) and flatten tokens into styled inline content."""
    delims = [t for t in tokens if t.kind == "delim"]
    floors: dict[tuple[str, bool, int], int] = {}
    i = 0
    while i < len(delims):
        closer = delims[i]
        if not (closer.active and closer.closes):
            i += 1
            continue
        key = (closer.char, closer.opens, closer.size % 3)
        j, floor = i - 1, floors.get(key, -1)
        while j > floor and not _pairs(delims[j], closer):
            j -= 1
        if j <= floor:
            floors[key] = i - 1
            closer.active = closer.opens
            i += 1
            continue
        opener = delims[j]
        width = 2 if opener.count >= 2 and closer.count >= 2 else 1
        style = "strike" if closer.char == "~" else "bold" if width == 2 else "italic"
        opener.starts.append(style)
        closer.ends.append(style)
        opener.count -= width
        closer.count -= width
        for between in delims[j + 1 : i]:
            between.active = False
        opener.active = opener.count > 0
        if closer.count == 0:
            closer.active = False
            i += 1

    out: list[Inline] = []
    active: Counter[str] = Counter()
    for token in tokens:
        active.subtract(token.ends)
        styles = {s: True for s in _STYLES if active[s] > 0}
        if token.kind == "link":
            items = [_text(i["text"], {**i["styles"], **styles}) for i in token.items]
            out.append({"type": "link", "href": token.href, "content": _merge(items)})
        elif token.items:
            out += [
                _text(i["text"], {**i["styles"], **styles}) if i["type"] == "text" else i for i in token.items
            ]
        elif value := token.char * token.count if token.kind == "delim" else token.text:
            out.append(_text(value, {**styles, "code": True} if token.kind == "code" else styles))
        active.update(token.starts)
    return _merge(out)


def _pairs(opener: _Token, closer: _Token) -> bool:
    if not (opener.active and opener.opens and opener.char == closer.char):
        return False
    if opener.closes or closer.opens:
        return (opener.size + closer.size) % 3 != 0 or (opener.size % 3 == 0 and closer.size % 3 == 0)
    return True


def _merge(items: Iterable[Inline]) -> list[Inline]:
    out: list[Inline] = []
    for item in items:
        if item["type"] == "text":
            if not item["text"]:
                continue
            if out and out[-1]["type"] == "text" and out[-1]["styles"] == item["styles"]:
                out[-1] = _text(out[-1]["text"] + item["text"], item["styles"])
                continue
        out.append(item)
    return out


# ---------------------------------------------------------------------------------------------------------
# Markdown → blocks: block level

_FENCE = re.compile(r"^( {0,3})(`{3,}(?=[^`]*$)|~{3,})\s*(\S*)")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:(?:^|[ \t]+)#+)?[ \t]*$")
_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_QUOTE = re.compile(r"^ {0,3}> ?")
_ITEM = re.compile(r"^( *)([-*+]|(\d{1,9})[.)])(?:( +)(.*)|)$")
_CHECK = re.compile(r"^\[([ xX])\](?:[ \t]+|$)")
_ALERT = re.compile(r"^\s*\[!(\w+)\][+-]?[ \t]*(.*)$")
_DELIMITER_ROW = re.compile(r"^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
_DEFINITION = re.compile(
    r"^ {0,3}\[((?!\^)[^\[\]]+)\]:[ \t]*(?:<([^<>\s]+)>|([^\s<]\S*))(?:[ \t]+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?[ \t]*$"
)
_DIRECTIVE = re.compile(r"^\s*orbit:(\w+)\s+(\{.*\})\s*$", re.S)
_FRONT_MATTER_LINE = re.compile(r"^(?:[\w-][\w .-]*:(?:\s.*)?|\s+.*|- .*|#.*|)$")


def markdown_to_blocks(md: str) -> list[Block]:
    """Convert Markdown (CommonMark with GFM tables, task lists and alerts) to a block document."""
    lines = [_expand_tabs(line) for line in re.split(r"\r\n?|\n", (md or "").replace("\x00", ""))]
    if lines and lines[0].startswith("\ufeff"):
        lines[0] = lines[0][1:]
    out: list[Block] = []
    if (stop := _front_matter_end(lines)) is not None:
        # Metadata from other note apps is kept visible rather than silently lost.
        out.append(make_block("codeBlock", "\n".join(lines[1:stop]), language="yaml"))
        lines = lines[stop + 1 :]
    refs, lines = _definitions(lines)
    return out + _parse_blocks(lines, refs, 0)


def _expand_tabs(line: str) -> str:
    body = line.lstrip(" \t")
    return line[: len(line) - len(body)].expandtabs(4) + body


def _front_matter_end(lines: list[str]) -> int | None:
    if len(lines) < 3 or lines[0].rstrip() != "---" or not lines[1].strip():
        return None
    for i, line in enumerate(lines[1:200], start=1):
        if line.rstrip() == "---":
            return i if i > 1 and any(":" in x for x in lines[1:i]) else None
        if not _FRONT_MATTER_LINE.match(line):
            return None
    return None


def _definitions(lines: list[str]) -> tuple[dict[str, str], list[str]]:
    """Collect `[label]: url` lines, which may stand anywhere in the document except in code."""
    refs: dict[str, str] = {}
    rest: list[str] = []
    fence = ""
    for line in lines:
        if m := _FENCE.match(line):
            if not fence:
                fence = m[2]
            elif m[2][0] == fence[0] and len(m[2]) >= len(fence) and not m[3]:
                fence = ""
        elif not fence and (m := _DEFINITION.match(line)):
            refs.setdefault(_ref_key(m[1]), _unescape(m[2] or m[3]))
            continue
        rest.append(line)
    return refs, rest


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _starts_block(line: str, following: str = "") -> bool:
    """Whether a line ends the paragraph above it even without a blank line between them."""
    if _HEADING.match(line) or _FENCE.match(line) or _RULE.match(line) or _QUOTE.match(line):
        return True
    if line.lstrip().startswith("<!--") or _starts_table(line, following):
        return True
    if (m := _ITEM.match(line)) and (m[5] or "").strip():
        return m[3] is None or int(m[3]) == 1
    return False


def _starts_table(line: str, following: str) -> bool:
    if "|" not in line or not _DELIMITER_ROW.match(following):
        return False
    return "|" in following and len(_split_row(line)) == len(_split_row(following))


def _split_row(line: str) -> list[str]:
    line = line.strip()
    line = line.removeprefix("|")
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line)]


def _parse_blocks(lines: list[str], refs: dict[str, str], depth: int) -> list[Block]:
    if depth > MAX_DEPTH // 2:
        return _paragraph(lines, {})
    out: list[Block] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        following = lines[i + 1] if i + 1 < len(lines) else ""
        if not line.strip():
            i += 1
        elif m := _FENCE.match(line):
            body, i = _take_fence(lines, i + 1, m[2], len(m[1]))
            out.append(make_block("codeBlock", "\n".join(body), language=_language(m[3]) or "text"))
        elif m := _HEADING.match(line):
            # The editor offers three heading levels; deeper ones would look like body text.
            out.append(
                make_block("heading", _plain_images(_parse_inline(m[2] or "", refs)), level=min(len(m[1]), 3))
            )
            i += 1
        elif _RULE.match(line):
            out.append(make_block("divider"))
            i += 1
        elif _QUOTE.match(line):
            inner, i = _take_quote(lines, i)
            out.append(_quote(inner, refs, depth))
        elif m := _ITEM.match(line):
            start = m
            inner, i = _take_item(lines, i, m)
            out.append(_item(start, inner, refs, depth, previous=out[-1] if out else None))
        elif _starts_table(line, following):
            rows = [line]
            aligns = _split_row(following)
            i += 2
            # Short rows are padded, so without a limit a small text could turn into millions of cells.
            limit = max(1, 50_000 // len(aligns))
            while i < len(lines) and len(rows) < limit and lines[i].strip() and not _starts_block(lines[i]):
                rows.append(lines[i])
                i += 1
            out.append(_table([_split_row(r) for r in rows], aligns, refs))
        elif line.lstrip().startswith("$$") and (stop := _formula_end(lines, i)):
            out.append(
                make_block("paragraph", _parse_inline("\n".join(x.strip() for x in lines[i:stop]), refs))
            )
            i = stop
        elif line.lstrip().startswith("<!--"):
            comment, rest, i = _take_comment(lines, i)
            if directive := _directive(comment):
                out.append(directive)
            if rest.strip():
                lines[i - 1] = rest
                i -= 1
        else:
            text = [line]
            i += 1
            level = 0
            while i < len(lines) and lines[i].strip():
                if m := _SETEXT.match(lines[i]):
                    level = 1 if m[1][0] == "=" else 2
                    i += 1
                    break
                if _starts_block(lines[i], lines[i + 1] if i + 1 < len(lines) else ""):
                    break
                text.append(lines[i])
                i += 1
            if level:
                out.append(
                    make_block("heading", _plain_images(_parse_inline(_join(text), refs)), level=level)
                )
            else:
                out += _paragraph(text, refs)
    return out


def _language(info: str) -> str:
    return re.sub(r"[^\w+#.-]", "", info).lstrip(".")[:40]


def _take_fence(lines: list[str], i: int, fence: str, indent: int) -> tuple[list[str], int]:
    close = re.compile(rf"^ {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$")
    body = []
    while i < len(lines):
        if close.match(lines[i]):
            return body, i + 1
        body.append(lines[i][min(indent, _indent(lines[i])) :])
        i += 1
    while body and not body[-1].strip():
        body.pop()
    return body, i


def _take_quote(lines: list[str], i: int) -> tuple[list[str], int]:
    inner: list[str] = []
    while i < len(lines):
        if m := _QUOTE.match(lines[i]):
            inner.append(lines[i][m.end() :])
        elif (
            not lines[i].strip()
            or not inner[-1].strip()
            or _starts_block(lines[i])
            or _starts_block(inner[-1])
        ):
            break
        else:
            inner.append(lines[i])  # a paragraph may continue without the marker
        i += 1
    return inner, i


def _take_item(lines: list[str], i: int, m: re.Match[str]) -> tuple[list[str], int]:
    """Lines that belong to a list item, with its indentation removed."""
    gap = len(m[4]) if (m[5] or "").strip() else 1
    base = len(m[1])
    offset = base + len(m[2]) + (gap if gap <= 4 else 1)
    inner = [" " * (gap - 1 if gap > 4 else 0) + (m[5] or "").rstrip()]
    i += 1
    fence = ""
    while i < len(lines):
        line = lines[i]
        indent = _indent(line)
        if not line.strip():
            # A blank line stays inside only when the item goes on after it.
            j = i
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j == len(lines) or _indent(lines[j]) < (offset if not _nested(lines[j], base) else base + 2):
                break
            inner += [""] * (j - i)
            i = j
            continue
        if indent >= offset:
            inner.append(line[offset:])
        elif not fence and _nested(line, base):
            inner.append(line[min(indent, offset) :])
        elif fence or not inner[-1].strip() or _ITEM.match(line) or _starts_block(line):
            break
        else:
            inner.append(line.lstrip())
        if f := _FENCE.match(inner[-1]):
            fence = "" if fence and f[2][0] == fence[0] and len(f[2]) >= len(fence) else fence or f[2]
        i += 1
    return inner, i


def _nested(line: str, base: int) -> bool:
    """Sub-items are often indented by two spaces even below "1. ", which strict rules would not accept."""
    return _indent(line) >= base + 2 and _ITEM.match(line) is not None


def _formula_end(lines: list[str], i: int) -> int:
    """End of a display formula that spans several lines, or 0. Lines like "= 0" in it are not markup."""
    if lines[i].count("$$") != 1:
        return 0
    for j in range(i + 1, min(len(lines), i + 200)):
        if "$" in lines[j]:
            return j + 1 if lines[j].rstrip().endswith("$$") and lines[j].count("$") == 2 else 0
    return 0


def _take_comment(lines: list[str], i: int) -> tuple[str, str, int]:
    text = lines[i].lstrip()[4:]
    i += 1
    while "-->" not in text:
        if i == len(lines):
            return text, "", i
        text += "\n" + lines[i]
        i += 1
    comment, rest = text.split("-->", 1)
    return comment, rest, i


def _directive(comment: str) -> Block | None:
    """Restore a block that has no Markdown equivalent (see `_directive_md`)."""
    m = _DIRECTIVE.match(comment)
    if m is None or m[1] != "taskView":
        return None
    try:
        props = json.loads(m[2])
    except ValueError:
        return None
    known = _DEFAULT_PROPS[m[1]]
    return make_block(m[1], **{k: v for k, v in _dict(props).items() if k in known and isinstance(v, str)})


def _join(lines: list[str]) -> str:
    """Join the lines of a paragraph. Line breaks are kept, as in the editor, except in hard-wrapped text."""
    lines = [line.strip(" \t") for line in lines]
    return (" " if _hard_wrapped(lines) else "\n").join(lines)


def _hard_wrapped(lines: list[str]) -> bool:
    """Whether lines were broken at a fixed width: each is as full as the next word allows, and most breaks
    fall inside a sentence. Deliberate line breaks in notes do not look like that."""
    width = max(map(len, lines))
    if len(lines) < 2 or not 60 <= width <= 120 or any(line.endswith("\\") for line in lines[:-1]):
        return False
    full = all(len(a) + 1 + len(b.split(" ", 1)[0]) >= width for a, b in pairwise(lines))
    return full and 2 * sum(line[:1].islower() for line in lines[1:]) > len(lines) - 1


def _paragraph(lines: list[str], refs: dict[str, str]) -> list[Block]:
    items = _parse_inline(_join(lines), refs) if lines else []
    if len(items) == 1 and items[0]["type"] == "link" and (block := _standalone_link(items[0])):
        return [block]
    out: list[Block] = []
    run: list[Inline] = []
    for item in [*items, None]:
        if item is not None and item["type"] != "image":
            run.append(item)
            continue
        if run := _trim(run):
            out.append(make_block("paragraph", run))
        run = []
        if item is not None:
            out.append(make_block("image", name=item["name"], url=item["url"], caption=item["caption"]))
    return out


def _standalone_link(link: Inline) -> Block | None:
    label = inline_text(link["content"])
    if m := PAGE_HREF.match(link["href"]):
        return make_block("pageLink", pageId=m[1].lower(), title=label)
    if FILE_HREF.match(link["href"]):
        return make_block("file", name=label, url=link["href"])
    return None


def _trim(items: list[Inline]) -> list[Inline]:
    """Drop the whitespace that is left at the edges when a paragraph is split around an image."""
    items = list(items)
    if items and items[0]["type"] == "text":
        items[0] = _text(items[0]["text"].lstrip(), items[0]["styles"])
    if items and items[-1]["type"] == "text":
        items[-1] = _text(items[-1]["text"].rstrip(), items[-1]["styles"])
    return _merge(items)


def _plain_images(items: list[Inline]) -> list[Inline]:
    """Where only text can stand, an image becomes a link to it."""
    return _merge(
        {"type": "link", "href": i["url"], "content": [_text(i["name"] or i["url"])]}
        if i["type"] == "image" and safe_href(i["url"])
        else _text(i["name"])
        if i["type"] == "image"
        else i
        for i in items
    )


def _quote(lines: list[str], refs: dict[str, str], depth: int) -> Block:
    alert = next((_ALERT.match(line) for line in lines if line.strip()), None)
    tone = _ALERT_TO_TONE.get(alert[1].lower()) if alert else None
    if alert and tone:
        first = next(i for i, line in enumerate(lines) if line.strip())
        lines = ([f"**{alert[2]}**", ""] if alert[2].strip() else []) + lines[first + 1 :]
    inner = _parse_blocks(lines, refs, depth + 1)
    content: list[Inline] = []
    while inner and inner[0]["type"] in ("paragraph", "heading") and not inner[0]["children"]:
        block = inner.pop(0)
        content += ([_text("\n\n")] if content else []) + block["content"]
    if tone:
        return make_block("callout", _merge(content), children=inner, tone=tone)
    return make_block("quote", _merge(content), children=inner)


def _item(
    m: re.Match[str], lines: list[str], refs: dict[str, str], depth: int, previous: Block | None
) -> Block:
    check = _CHECK.match(lines[0])
    if check:
        lines = [lines[0][check.end() :], *lines[1:]]
    inner = _parse_blocks(lines, refs, depth + 1)
    content: list[Inline] = []
    if inner and lines[0].strip() and inner[0]["type"] in ("paragraph", "heading"):
        content = inner.pop(0)["content"]
    if check:
        return make_block("checkListItem", content, children=inner, checked=check[1] != " ")
    if m[3] is None:
        return make_block("bulletListItem", content, children=inner)
    first = previous is None or previous["type"] != "numberedListItem"
    start = {"start": int(m[3])} if first and int(m[3]) != 1 else {}
    return make_block("numberedListItem", content, children=inner, **start)


def _table(rows: list[list[str]], delimiters: list[str], refs: dict[str, str]) -> Block:
    aligns = [
        "center" if d.startswith(":") and d.endswith(":") else "right" if d.endswith(":") else "left"
        for d in delimiters
    ]
    header = 1
    if len(rows) > 1 and not any(rows[0]):
        rows, header = rows[1:], 0
    content: dict[str, Any] = {"type": "tableContent", "columnWidths": [None] * len(aligns)}
    if header:
        content["headerRows"] = header
    content["rows"] = [
        {
            "cells": [
                {
                    "type": "tableCell",
                    "content": _plain_images(_parse_inline(cell, refs)),
                    "props": {**_CELL_PROPS, "textAlignment": align},
                }
                for cell, align in zip(row + [""] * len(aligns), aligns, strict=False)
            ]
        }
        for row in rows
    ]
    return make_block("table", content)


# ---------------------------------------------------------------------------------------------------------
# Blocks → Markdown: inline level

_MARKS = {"bold": "**", "italic": "*", "strike": "~~"}
_TAGS = {"bold": "strong", "italic": "em", "strike": "del", "underline": "u", "code": "code"}
_ESCAPABLE = re.compile(rf"{_MATH.pattern}|[\\`*_~\[\]<&]")
_MATH_OR_BREAK = re.compile(rf"{_MATH.pattern}|\n")
_STRICT = re.compile(r"[\\`*_~\[\]<>&$!]|(?<=http)(?=://)|(?<=https)(?=://)|(?<=www)(?=\.)")
_LINE_START = re.compile(
    r"#{1,6}(?:\s|$)|[-+*](?:\s|$)|>|~~~|=+\s*$|\[(?:[ xX]\](?:\s|$)|!\w+\]|[^\[\]]+\]:)"
)
_LINE_NUMBER = re.compile(r"(\d{1,9})([.)])(?=\s|$)")


@dataclass(slots=True, frozen=True)
class _Run:
    text: str
    marks: frozenset[str] = frozenset()
    href: str = ""

    @property
    def solid(self) -> bool:
        return bool(self.href or "code" in self.marks or self.text.strip())


def _runs(content: Any) -> list[_Run]:
    """Normalised inline content: equal content always gives equal runs, whatever form it came in."""
    raw: list[_Run] = []
    for item in content if isinstance(content, list) else [content]:
        if isinstance(item, dict) and item.get("type") == "link":
            href = safe_href(_str(item.get("href")))
            inner = item.get("content")
            raw += [
                _Run(r.text, r.marks, href or r.href)
                for r in _runs(inner if isinstance(inner, list) else [inner])
            ]
        elif isinstance(item, dict):
            styles = _dict(item.get("styles"))
            raw.append(_Run(inline_text(item), frozenset(s for s in _STYLES if styles.get(s) is True)))
        elif isinstance(item, str):
            raw.append(_Run(item))

    split: list[_Run] = []
    for run in raw:
        run = _Run(re.sub(r"\r\n?", "\n", run.text), run.marks, run.href)
        for part in [run] if run.href or "code" in run.marks else _link_addresses(run):
            body = part.text.strip()
            if not part.marks or "code" in part.marks or not body:
                split.append(part)
                continue
            at = part.text.index(body)
            for piece in (part.text[:at], body, part.text[at + len(body) :]):
                split.append(_Run(piece, part.marks, part.href))
    return _merge_runs(_neutral_spaces([r for r in split if r.text]))


def _link_addresses(run: _Run) -> Iterator[_Run]:
    """Written-out addresses are links in Markdown, so they are treated as links from the start."""
    at = 0
    for m in _BARE_URL.finditer(run.text):
        address = _trim_url(m[0])
        if not _BARE_URL.fullmatch(address):
            continue
        yield _Run(run.text[at : m.start()], run.marks)
        yield _Run(address, run.marks, _address_href(address))
        at = m.start() + len(address)
    yield _Run(run.text[at:], run.marks)


def _neutral_spaces(runs: list[_Run]) -> Iterator[_Run]:
    """Whitespace keeps only the styles shared by both neighbours: `**bold **` is not valid emphasis."""
    solid = [i for i, r in enumerate(runs) if r.solid]
    for i, run in enumerate(runs):
        if not run.solid:
            at = bisect_right(solid, i)
            before = runs[solid[at - 1]].marks if at else frozenset()
            after = runs[solid[at]].marks if at < len(solid) else frozenset()
            run = _Run(run.text, (before & after) - {"code"})
        yield run


def _merge_runs(runs: Iterable[_Run]) -> list[_Run]:
    """Join equal neighbours; drop spaces at the edges and around line breaks, which Markdown cannot keep."""
    out: list[_Run] = []
    for run in runs:
        text = "\n".join(_strip_inner(run.text.split("\n")))
        while out and text.startswith("\n") and out[-1].text[-1] in " \t":
            last = out.pop()
            if rest := last.text.rstrip(" \t"):
                out.append(_Run(rest, last.marks, last.href))
        if not out:
            text = text.lstrip()
        elif out[-1].text.endswith("\n"):
            text = text.lstrip(" \t")
        if not text:
            continue
        if out and out[-1].marks == run.marks and out[-1].href == run.href:
            text = out.pop().text + text
        out.append(_Run(text, run.marks, run.href))
    while out:
        last = out.pop()
        if rest := last.text.rstrip():
            out.append(_Run(rest, last.marks, last.href))
            break
    return out


def _inline_md(content: Any, *, line_break: str = "\\\n") -> str:
    return _runs_md(_runs(content), line_break)


def _strip_inner(lines: list[str]) -> Iterator[str]:
    """Strip the ends of lines that face a line break, but not the outer ends."""
    last = len(lines) - 1
    for i, line in enumerate(lines):
        if i:
            line = line.lstrip(" \t")
        yield line if i == last else line.rstrip(" \t")


def _runs_md(runs: list[_Run], line_break: str) -> str:
    """Inline Markdown that reads back as the same content.

    Readable delimiters and few escapes are tried first. Some combinations cannot be written that way, for
    example bold text ending in a quotation mark right before a letter; those fall back to explicit tags.
    """
    if line_break == " ":
        runs = _merge_runs(_Run(r.text.replace("\n", " "), r.marks, r.href) for r in runs)

    def write(*, strict: bool) -> str:
        # Line breaks inside a formula belong to the formula.
        return _MATH_OR_BREAK.sub(
            lambda m: line_break if m[0] == "\n" else m[0], _render(runs, strict=strict)
        )

    text = write(strict=False)
    if (len(runs) > 1 or _SPECIAL.search(text)) and _runs(_parse_inline(text, {})) != runs:
        text = write(strict=True)
    if line_break == "\\\n":
        text = line_break.join(map(_escape_line_start, text.split(line_break)))
    return text


def _paragraphs_md(content: Any) -> str:
    """Text of a quote, where an empty line separates paragraphs."""
    paragraphs: list[list[_Run]] = [[]]
    for run in _runs(content):
        first, *rest = re.split(r"\n{2,}", run.text)
        paragraphs[-1].append(_Run(first, run.marks, run.href))
        paragraphs += [[_Run(part, run.marks, run.href)] for part in rest]
    texts = (_runs_md(_merge_runs(r for r in runs if r.text), "\\\n") for runs in paragraphs)
    return "\n\n".join(text for text in texts if text)


def _escape_line_start(line: str) -> str:
    if _LINE_START.match(line) or _DELIMITER_ROW.match(line):
        return "\\" + line
    return _LINE_NUMBER.sub(r"\1\\\2", line, count=1) if _LINE_NUMBER.match(line) else line


def _render(runs: list[_Run], *, strict: bool, in_link: bool = False) -> str:
    parts: list[tuple[frozenset[str], str]] = []
    i = 0
    while i < len(runs):
        run = runs[i]
        if run.href and not in_link:
            j = i
            while j < len(runs) and runs[j].href == run.href:
                j += 1
            shared = frozenset.intersection(*(r.marks for r in runs[i:j])) - {"code"}
            inner = [_Run(r.text, r.marks - shared) for r in runs[i:j]]
            parts.append((shared, _link_md(inner, run.href, strict=strict)))
            i = j
            continue
        if "code" in run.marks:
            body = f"<code>{_escape(run.text, strict, in_link)}</code>" if strict else _code_md(run.text)
        else:
            body = _escape(run.text, strict, in_link)
        parts.append((run.marks - {"code"}, body))
        i += 1

    # How many parts in a row share a style: the longest one is opened first, which keeps nesting minimal.
    reach: list[dict[str, int]] = [{} for _ in range(len(parts) + 1)]
    for i in range(len(parts) - 1, -1, -1):
        reach[i] = {mark: reach[i + 1].get(mark, 0) + 1 for mark in parts[i][0]}

    out: list[str] = []
    stack: list[str] = []
    for i, (marks, body) in enumerate([*parts, (frozenset(), "")]):
        keep = next((k for k, mark in enumerate(stack) if mark not in marks), len(stack))
        out += [_mark(mark, strict, close=True) for mark in reversed(stack[keep:])]
        del stack[keep:]
        for mark in sorted(marks - set(stack), key=lambda m: (-reach[i][m], _STYLES.index(m))):
            out.append(_mark(mark, strict))
            stack.append(mark)
        out.append(body)
    return "".join(out)


def _mark(style: str, strict: bool, *, close: bool = False) -> str:
    if strict or style not in _MARKS:
        return f"</{_TAGS[style]}>" if close else f"<{_TAGS[style]}>"
    return _MARKS[style]


def _escape(text: str, strict: bool, in_link: bool) -> str:
    if strict:
        return _STRICT.sub(lambda m: "\\" + m[0], text)

    def replace(m: re.Match[str]) -> str:
        ch = m[0]
        before, after = text[m.start() - 1 : m.start()], text[m.end() : m.end() + 1]
        if len(ch) > 1:  # a formula
            needed = False
        elif ch == "\\":
            needed = after in _PUNCT or after in ("", "\n")
        elif ch in "*_":
            inside_word = ch == "_" and before.isalnum() and after.isalnum()
            needed = not inside_word and not (before.isspace() and after.isspace())
        elif ch == "~":
            needed = "~" in (before, after)
        elif ch == "[":
            needed = in_link or _BRACKET_PAIR.match(text, m.end()) is not None
        elif ch == "]":
            needed = in_link
        elif ch == "<":
            needed = after.isalpha() or after in ("/", "!", "?")
        elif ch == "&":
            needed = _ENTITY.match(text, m.start()) is not None
        else:
            needed = True
        return "\\" + ch if needed else ch

    return _ESCAPABLE.sub(replace, text)


def _code_md(text: str) -> str:
    fence = "`"
    while fence in text:
        fence += "`"
    pad = " " if text.startswith(("`", " ")) or text.endswith(("`", " ")) else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _link_md(inner: list[_Run], href: str, *, strict: bool) -> str:
    if not strict and len(inner) == 1 and not inner[0].marks:
        text = inner[0].text
        if _BARE_URL.fullmatch(text) and _trim_url(text) == text and _address_href(text) == href:
            return text
        if href == f"mailto:{text}":
            return f"<{text}>"
    return f"[{_render(inner, strict=strict, in_link=True)}]({_destination(href)})"


def _destination(url: str, title: str = "") -> str:
    url = re.sub(r"&(?=#?\w+;)", "&amp;", url)
    if re.search(r"[()\s]", url):
        url = "<" + re.sub(r"\s", "%20", url) + ">"
    if not title:
        return url
    title = re.sub(r"\s+", " ", title)
    return '{} "{}"'.format(url, re.sub(r'(["\\])', r"\\\1", title))


# ---------------------------------------------------------------------------------------------------------
# Blocks → Markdown: block level


def blocks_to_markdown(blocks: Any) -> str:
    """Readable Markdown. Colours and column widths have no equivalent and are left out."""
    text = _blocks_md(blocks, 0)
    return text + "\n" if text else ""


def _blocks_md(blocks: Any, depth: int) -> str:
    if depth > MAX_DEPTH:
        return ""
    out: list[str] = []
    previous = ""
    number = 0
    for block in _list(blocks):
        if not isinstance(block, dict):
            continue
        kind = _str(block.get("type"))
        if kind == "numberedListItem":
            start = _dict(block.get("props")).get("start")
            number = (
                number + 1 if previous == kind else start if type(start) is int and 0 <= start < 10**9 else 1
            )
        text = _block_md(kind, block, number, depth)
        if not text:
            continue
        if out:
            same_list = {kind, previous} <= _LIST_ITEMS and (
                kind == previous or "numberedListItem" not in (kind, previous)
            )
            out.append("\n" if same_list else "\n\n")
        out.append(text)
        previous = kind
    return "".join(out)


def _block_md(kind: str, block: Block, number: int, depth: int) -> str:
    props = _dict(block.get("props"))
    content = block.get("content")
    children = _blocks_md(block.get("children"), depth + 1)

    if kind in _LIST_ITEMS:
        marker = f"{number}." if kind == "numberedListItem" else "-"
        box = ("[x] " if props.get("checked") is True else "[ ] ") if kind == "checkListItem" else ""
        pad = " " * (len(marker) + 1)
        own = _inline_md(content)
        text = f"{marker} {box}{own}".rstrip().replace("\n", "\n" + pad)
        if children:
            first = children.split("\n", 1)[0]
            tight = _ITEM.match(first) and (_starts_block(first) or not own)
            text += ("\n" if tight else "\n\n") + _prefix(children, pad)
        return text

    if kind in ("quote", "callout"):
        text = _join_blocks(_paragraphs_md(content), children)
        if kind == "callout":
            alert = _TONE_TO_ALERT.get(_str(props.get("tone")), "NOTE")
            return _prefix(f"[!{alert}]" + ("\n" + text if text else ""), "> ")
        return _prefix(text, "> ") if text else ""

    return _join_blocks(_plain_block_md(kind, block, props, content), children)


def _plain_block_md(kind: str, block: Block, props: dict[str, Any], content: Any) -> str:
    if kind == "heading":
        level = props.get("level")
        text = _inline_md(content, line_break=" ")
        text = re.sub(r"(^|\s)(#+)$", r"\1\\\2", text)
        return "#" * (level if type(level) is int and 1 <= level <= 6 else 1) + f" {text}" if text else ""
    if kind == "codeBlock":
        code = inline_text(content)
        fence = "`" * max(3, *(len(run) + 1 for run in re.findall(r"`+", code)), 3)
        language = _language(_str(props.get("language")))
        return f"{fence}{'' if language == 'text' else language}\n{code}\n{fence}"
    if kind == "divider":
        return "---"
    if kind == "table":
        return _table_md(content)
    if kind == "taskView":
        return _directive_md(kind, props)
    if kind == "pageLink":
        title = _str(props.get("title"))
        id_ = _uuid(props.get("pageId"))
        return f"[{_escape(title, False, True) or '…'}](/p/{id_})" if id_ else _inline_md(title)
    if kind in ("image", "file", "video", "audio"):
        return _media_md(kind, props)
    return _inline_md(content if inline_text(content) else block_text(block))


def _media_md(kind: str, props: dict[str, Any]) -> str:
    raw, name, caption = (_str(props.get(k)).strip() for k in ("url", "name", "caption"))
    label = _escape(re.sub(r"\s+", " ", name), False, True)
    if kind == "image" and (url := _safe_image(raw)):
        return f"![{label}]({_destination(url, caption)})"
    if url := safe_href(raw):
        return f"[{label or _escape(url, False, True)}]({_destination(url)})"
    return _inline_md(name or caption)


def _table_md(content: Any) -> str:
    rows = _table_rows(content)
    width = 0
    grid: list[list[str]] = []
    aligns: list[str] = []
    for row in rows:
        cells: list[str] = []
        for inline, props in row:
            cells.append(_inline_md(inline, line_break="<br>").replace("|", "\\|"))
            align = _str(props.get("textAlignment"))
            if len(aligns) < len(cells):
                aligns.append({"center": ":---:", "right": "---:"}.get(align, "---"))
            span = props.get("colspan")
            cells += [""] * (min(span, 100) - 1 if type(span) is int and span > 1 else 0)
        width = max(width, len(cells))
        grid.append(cells)
    if not width:
        return ""
    if not _dict(content).get("headerRows"):
        grid.insert(0, [])  # the format requires a header line; an empty one marks its absence
    lines = ["| " + " | ".join(cells + [""] * (width - len(cells))) + " |" for cells in grid]
    lines.insert(1, "| " + " | ".join((aligns + ["---"] * width)[:width]) + " |")
    return "\n".join(lines)


def _directive_md(kind: str, props: dict[str, Any]) -> str:
    """Blocks without a Markdown equivalent travel in a comment: invisible elsewhere, restored on import."""
    known = {k: v for k, v in props.items() if k in _DEFAULT_PROPS[kind] and isinstance(v, str)}
    return f"<!-- orbit:{kind} {json.dumps(known, ensure_ascii=False).replace('>', '\\u003e')} -->"


def _join_blocks(first: str, second: str) -> str:
    return "\n\n".join(part for part in (first, second) if part)


def _prefix(text: str, prefix: str) -> str:
    return "\n".join(
        (prefix + line).rstrip() if not line.strip() else prefix + line for line in text.split("\n")
    )
