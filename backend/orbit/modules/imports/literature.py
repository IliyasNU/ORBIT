"""Books, articles and links of a reading list."""

from __future__ import annotations

import re
from collections.abc import Sequence

from orbit.nlp.text import DASH, clip, fold, squash

from .document import URL
from .schemas import MaterialDraft, ResourceKind, web_url
from .sections import Part


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


_OPTIONAL = _i(r"recommended|optional|suggested|supplementary|additional|further|secondary|дополнительн|рекомендуем|рекомендован|факультатив|по\s+желанию")
_REQUIRED = _i(r"required|main|core|primary|mandatory|основн|обязательн")
_FLAG = _i(
    r"^\s*(?P<flag>(?:required|recommended|optional|suggested|main|core|primary|supplementary|additional|further|mandatory|основн\w+|дополнительн\w+|обязательн\w+|рекомендуем\w+|рекомендован\w+|дополнительно|основное|обязательно)"
    r"(?:\s+(?:text\s?books?|books?|texts?|readings?|literature|materials?|reading\s+list|учебник\w*|литератур\w+|источник\w*|пособи\w+|чтение|книг\w+))?)\s*[:—–-]\s+"
)
_LABEL = _i(r"^\s*(?:text\s?books?|books?|literature|references|resources|materials|учебник\w*|литература|книг[аи]|источники|пособие|материалы|ссылки)\s*[:—–-]\s+")
_PAGES = _i(rf"\s*[.,;]?\s*(?:{DASH}\s*)?(?:\d{{2,4}}\s*(?:с|стр|p|pp|pages)\b\.?|pp?\.\s*\d+(?:\s*{DASH}\s*\d+)?)\s*\.?\s*$")
_BOOKISH = _i(
    r"(?<!\d)(?:19|20)\d\d(?!\d)|\b(?:isbn|изд\w*|edition|ed\.|press|publish\w*|vol\.|том|т\.\s?\d|ч\.\s?\d|глав\w+|chapters?|юрайт|лань|питер|мцнмо|физматлит|наука|просвещение|springer|wiley|pearson|elsevier|o'reilly|cambridge|oxford|mcgraw)\b"
    r"|^[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.|[А-ЯЁ]\.\s?[А-ЯЁ]\.\s?[А-ЯЁ][а-яё]+|\b[A-Z][a-z]+,?\s+(?:[A-Z]\.\s?)+|[«“\"][^»”\"]{4,}[»”\"]"
)
_ARTICLE = _i(r"\bjournal\b|журнал|\bdoi\b|arxiv|\barticle\b|статья|\bpaper\b|\s//\s|\bproceedings\b|\bin:\s|вестник|№\s*\d+\s*[.,(]")
_VIDEO = _i(r"youtube\.com|youtu\.be|vimeo\.com|\bvideo\b|видео|coursera\.org|видеолекци|\blectures?\s+(?:by|on\s+youtube)|плейлист|playlist|лекции\s+[А-ЯЁ]")
_NOT_READING = _i(r"moodle\b.*(?:все|all|will\s+be)|(?:all|все)\s+(?:course\s+)?(?:materials|материалы)|calculator|калькулятор|laptop|ноутбук|будут\s+(?:доступн|размещ)|will\s+be\s+(?:posted|provided|available)")


def material_kind(text: str, url: str) -> ResourceKind:
    if _VIDEO.search(url) or (url and _VIDEO.search(text)):
        return "video"
    if _ARTICLE.search(text) and not re.search(r"\b(?:изд|edition|ed\.|press|учебник)", text, re.IGNORECASE):
        return "article"
    bookish = _BOOKISH.search(URL.sub("", text)) is not None
    return "book" if bookish or not url else "link"


def _split(text: str) -> list[str]:
    """Several sources in one paragraph are separated by semicolons."""
    pieces = [p for p in re.split(r";\s+", text) if p.strip()]
    return pieces if len(pieces) > 1 and all(len(p) > 12 for p in pieces) else [text]


def find_materials(parts: Sequence[Part]) -> list[MaterialDraft]:
    out: list[MaterialDraft] = []
    seen: set[str] = set()
    flag: bool | None = None
    section = -1
    for part in parts:
        if part.topic != "materials":
            continue
        if part.section != section:
            section = part.section
            heading = part.heading
            flag = False if _OPTIONAL.search(heading) else True if _REQUIRED.search(heading) else None
        if part.line.kind == "heading" or part.text.strip(" :") == part.heading:
            continue
        text = part.text
        if m := _FLAG.match(text):
            flag = _OPTIONAL.search(m["flag"]) is None
            text = text[m.end() :]
        elif m := _LABEL.match(text):
            text = text[m.end() :]
        if not text.strip():
            continue
        pieces = _split(text)
        for piece in pieces:
            material = _material(piece, part, flag, alone=len(pieces) == 1)
            if material and (key := re.sub(r"\W+", "", fold(material.title))[:60]) not in seen:
                seen.add(key)
                out.append(material)
    return out[:200]


def _material(text: str, part: Part, flag: bool | None, *, alone: bool) -> MaterialDraft | None:
    if part.line.kind == "row":
        cells = [c for c in part.line.cells if re.search(r"[^\W\d_]{3}", c)]
        text = squash(max(cells, key=len)) if cells else ""
    links = [(t, u) for t, u in part.line.links if t in text or u in text or (alone and len(part.line.links) == 1)]
    url = web_url(links[0][1]) if links else ""
    title = URL.sub(lambda m: "" if len(URL.sub("", text).strip(" .,:;()—–-")) > 3 else m.group(), text)
    title = re.sub(r"\(\s*\)|\[\s*\]", "", title)
    title = squash(re.sub(r"\s*(?:url|ссылка|режим\s+доступа|available\s+at|доступно(?:\s+по\s+(?:ссылке|адресу))?|дата\s+обращения.*)\s*:?\s*$", "", title.strip(" .,:;—–-"), flags=re.IGNORECASE))
    title = _PAGES.sub("", title).strip(" ,:;—–-(")
    if title.endswith((" М", " СПб")):
        title = title.rsplit(" ", 1)[0].strip(" .,—–-")
    if len(title) < 4 or not re.search(r"[^\W\d_]{3}", title) or _NOT_READING.search(text):
        return None
    if not url and not _BOOKISH.search(text) and (part.line.kind != "bullet" or len(title.split()) < 2 or len(title) > 200):
        return None
    required = flag if flag is not None else (not _OPTIONAL.search(text) and material_kind(text, url) == "book")
    return MaterialDraft(title=clip(title, 300), url=url, kind=material_kind(text, url), required=required)
