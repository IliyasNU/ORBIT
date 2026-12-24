"""Fuzzy matching of course and project names.

The same course is written as "Математический анализ II" in a syllabus, "Мат. анализ 2" in a timetable and "@матан"
in the capture bar. Matching works on words: numerals must agree, abbreviations and case endings are tolerated,
transliteration and a small set of everyday subject names are understood.
"""

from __future__ import annotations

import re
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import pairwise
from typing import TypeVar

from .text import fold, latin_lookalikes, roman

K = TypeVar("K", bound=Hashable)

# Every group names one subject; the first spelling is the canonical one.
_SUBJECTS: tuple[tuple[str, ...], ...] = (
    ("математический анализ", "матанализ", "матан", "mathematical analysis", "calculus"),
    ("линейная алгебра", "линал", "linear algebra"),
    ("аналитическая геометрия", "ангем", "analytic geometry", "analytical geometry"),
    ("теория вероятностей", "теорвер", "тервер", "probability theory", "theory of probability", "probability"),
    ("математическая статистика", "матстат", "mathematical statistics"),
    ("дискретная математика", "дискретка", "discrete mathematics", "discrete math"),
    ("дифференциальные уравнения", "диффуры", "дифуры", "differential equations"),
    ("численные методы", "чмы", "numerical methods"),
    ("математическая логика", "матлог", "mathematical logic"),
    ("структуры данных", "data structures"),
    ("алгоритмы", "алгосы", "algorithms"),
    ("базы данных", "базы", "бд", "databases", "database systems", "database"),
    ("операционные системы", "операционки", "operating systems"),
    ("компьютерные сети", "computer networks", "networking"),
    ("архитектура компьютера", "архитектура эвм", "архитектура компьютерных систем", "computer architecture"),
    ("машинное обучение", "machine learning"),
    ("искусственный интеллект", "artificial intelligence"),
    ("программная инженерия", "software engineering"),
    ("веб разработка", "web development"),
    ("программирование", "прога", "programming"),
    ("физика", "physics"),
    ("химия", "chemistry"),
    ("биология", "biology"),
    ("статистика", "statistics"),
    ("механика", "mechanics"),
    ("теоретическая механика", "термех", "theoretical mechanics"),
    ("сопротивление материалов", "сопромат", "strength of materials"),
    ("история казахстана", "history of kazakhstan", "kazakhstan history", "современная история казахстана"),
    ("философия", "philosophy"),
    ("экономика", "economics"),
    ("социология", "sociology"),
    ("психология", "psychology"),
    ("политология", "political science"),
    ("физическая культура", "физкультура", "физра", "физ культура", "physical education"),
    ("английский язык", "английский", "инглиш", "english language", "english"),
    ("казахский язык", "казахский", "kazakh language", "kazakh"),
    ("русский язык", "русский", "russian language", "russian"),
    ("академическое письмо", "academic writing"),
)


def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


_STOP = _set(
    "и в во на по с со для к о об из the a an of to in on for and with de дисциплина дисциплины курс курса course class "
    "модуль учебная учебный"
)
# Words that say little about the subject on their own.
_GENERIC = _set(
    "основы введение начала общая общий прикладная прикладной introduction introductory intro fundamentals foundations "
    "principles basic basics general applied elements topics"
)
_WORD = re.compile(r"[^\W_]+(?:[+#]+)?")

_RU_LATIN = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "i",
        "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
        "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "u", "я": "ya",
        "ә": "a", "ғ": "g", "қ": "k", "ң": "n", "ө": "o", "ұ": "u", "ү": "u", "һ": "h", "і": "i",
    }
)  # fmt: skip
_LATIN_VARIANTS = tuple(
    (re.compile(p), r)
    for p, r in (
        ("shch|sch", "sh"), ("kh", "h"), ("t[sz]", "c"), ("ph", "f"), ("th", "t"), ("ck", "k"), ("w", "v"), ("x", "ks"),
        ("q", "k"), ("[yj]", "i"), ("i+(?=[aeou])", ""), (r"(.)\1+", r"\1"),
    )
)  # fmt: skip


@lru_cache(maxsize=4096)
def skeleton(word: str) -> str:
    """Sound-alike key shared by Cyrillic words and their usual transliterations."""
    key = fold(word).translate(_RU_LATIN)
    for pattern, replacement in _LATIN_VARIANTS:
        key = pattern.sub(replacement, key)
    return key


def code_key(code: str) -> str:
    """`csci-151`, `СSCI151` and section numbers such as `CSCI 151-01` share one key."""
    code = latin_lookalikes(code.strip()).upper()
    m = re.match(r"([^\W\d_]{1,8})[\s\-–.]*(?:\([IVX]+\)\s*)?(\d{1,5}(?:[.,]\d{1,3})?)[\s\-]?([A-Z](?![\w]))?", code)
    if m:
        return f"{m[1]}{m[2]}{m[3] or ''}"
    m = re.match(r"(\d{1,2}\.\d{2,4}[A-Z]?)\b", code)
    return m[1] if m else re.sub(r"[\W_]+", "", code)


# --- titles ----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Title:
    words: tuple[str, ...]  # canonical content words
    numbers: tuple[int, ...]
    initials: frozenset[str] = field(default_factory=frozenset)


def _raw_words(text: str) -> list[str]:
    return _WORD.findall(fold(text))


@lru_cache(maxsize=1)
def _aliases() -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    pairs = [(tuple(alias.split()), tuple(group[0].split())) for group in _SUBJECTS for alias in group[1:]]
    return sorted(pairs, key=lambda p: -len(p[0]))


def _canonical(words: list[str]) -> list[str]:
    """Replace everyday names of subjects with their full names."""
    out: list[str] = []
    i = 0
    while i < len(words):
        for alias, full in _aliases():
            if tuple(words[i : i + len(alias)]) == alias:
                out += full
                i += len(alias)
                break
        else:
            out.append(words[i])
            i += 1
    return out


@lru_cache(maxsize=2048)
def _parse(title: str) -> _Title:
    raw = _raw_words(title)
    numbers = tuple(n for w in raw if (n := int(w) if w.isdigit() and len(w) <= 2 else roman(w)) and n <= 12)
    plain = [w for w in raw if not w.isdigit() and roman(w) is None]
    words = [w for w in _canonical(plain) if w not in _STOP]
    initials = {"".join(w[0] for w in group) for group in (plain, [w for w in plain if w not in _STOP]) if len(group) > 1}
    return _Title(tuple(dict.fromkeys(words)), numbers, frozenset(initials))


def _common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n


def _word_score(a: str, b: str) -> float:
    if a == b:
        return 1.0
    short, long = sorted((a, b), key=len)
    same = _common_prefix(a, b)
    if same >= 4 and same >= 0.66 * len(long) and len(long) - same <= 4:
        return 0.96  # another grammatical form
    if same == len(short) >= 3:
        return 0.85  # an abbreviation: "мат." for "математический"
    ka, kb = skeleton(a), skeleton(b)
    if min(len(ka), len(kb)) >= 3:
        if ka == kb:
            return 0.95
        same = _common_prefix(ka, kb)
        if same >= 5 and same >= 0.7 * max(len(ka), len(kb)):
            return 0.9
    return 0.0


def _weight(word: str) -> float:
    return 0.4 if word in _GENERIC else 1.0


@lru_cache(maxsize=16384)
def title_score(a: str, b: str) -> float:
    """0..1; from about 0.78 two titles can be treated as the same course."""
    x, y = _parse(a), _parse(b)
    if not x.words or not y.words:
        return 1.0 if a.strip() and fold(a.strip()) == fold(b.strip()) else 0.0
    if x.numbers and y.numbers and set(x.numbers) != set(y.numbers):
        return 0.0
    penalty = 1.0 if x.numbers == y.numbers else 0.92
    if _is_initials(x, y) or _is_initials(y, x):
        return 0.85 * penalty
    left = list(y.words)
    matched_x = matched_y = strength = 0.0
    pairs = 0
    for word in x.words:
        best = max(left, key=lambda w: _word_score(word, w), default=None)
        score = _word_score(word, best) if best else 0.0
        if best is None or not score:
            continue
        left.remove(best)
        matched_x += _weight(word) * score
        matched_y += _weight(best) * score
        strength += score
        pairs += 1
    if not pairs:
        return 0.0
    total_x, total_y = sum(map(_weight, x.words)), sum(map(_weight, y.words))
    dice = (matched_x + matched_y) / (total_x + total_y)
    contained = pairs == min(len(x.words), len(y.words))
    if contained and strength / pairs > 0.8 and (pairs > 1 or strength / pairs >= 0.95):
        dice += (1 - dice) / 2
    return min(1.0, dice) * penalty


def _is_initials(short: _Title, full: _Title) -> bool:
    return len(short.words) == 1 and len(short.words[0]) >= 3 and short.words[0] in full.initials


SAME_TITLE = 0.78


def best_title(title: str, options: Iterable[tuple[K, str]]) -> K | None:
    """The option that names the same course, or None when nothing fits or two options fit equally well."""
    scored = sorted(((title_score(title, other), key) for key, other in options), key=lambda s: -s[0])
    if not scored or scored[0][0] < SAME_TITLE:
        return None
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.02:
        return None
    return scored[0][1]


def find_course(title: str, code: str, courses: Sequence[tuple[K, str, str]]) -> K | None:
    """Match by code first, then by title. Courses are (key, title, code)."""
    wanted = code_key(code) if code.strip() else ""
    if wanted:
        same = [c for c in courses if c[2].strip() and code_key(c[2]) == wanted]
        if len(same) == 1:
            return same[0][0]
        if same:
            return best_title(title, [(k, t) for k, t, _ in same]) or same[0][0]
    # Different codes mean different courses, however similar their names are.
    options = [(k, t) for k, t, c in courses if not (wanted and c.strip())]
    return best_title(title, options) if title.strip() else None


# --- mentions ("@матан") ---------------------------------------------------------------------------


def _syllabic(query: str, words: Sequence[str]) -> bool:
    """`линал` = лин(ейная) + ал(гебра)."""
    if not query:
        return True
    if not words:
        return False
    limit = _common_prefix(query, words[0])
    return any(_syllabic(query[size:], words[1:]) for size in range(limit, 1, -1))


@lru_cache(maxsize=16384)
def mention_score(query: str, title: str, code: str = "") -> float:
    """How well a short handle typed after "@" names an item; 0 when it does not."""
    q = fold(query).strip()
    if not q:
        return 0.0
    if code.strip():
        key, wanted = code_key(code), latin_lookalikes(re.sub(r"[\W_]+", "", query)).upper()
        if wanted == key:
            return 1.0
        if len(wanted) >= 2 and key.startswith(wanted):
            return 0.8
    parsed = _parse(title)
    raw = [w for w in _raw_words(title) if w not in _STOP]
    keys, joined = [skeleton(w) for w in raw], skeleton(re.sub(r"[\W_]+", "", q))
    whole = "".join(keys)
    if not joined or not keys:
        return 0.0
    cover = min(1.0, len(joined) / max(1, len(whole)))
    if joined == whole:
        return 0.99
    if whole.startswith(joined) and (len(joined) >= 2 or cover > 0.5):
        return 0.8 + 0.1 * cover
    canonical = _canonical(_raw_words(query))
    if canonical != _raw_words(query):  # an everyday name of a subject
        if title_score(query, title) >= SAME_TITLE:
            return 0.88
        if set(canonical) <= set(parsed.words):
            return 0.78
    if len(joined) >= 2 and any(k.startswith(joined) for k in keys[1:]):
        return 0.7 + 0.1 * cover
    if len(q) >= 2 and any(skeleton(i) == joined or i == q for i in parsed.initials):
        return 0.75
    if len(joined) >= 4 and _syllabic(joined, keys):
        return 0.72
    if len(joined) >= 5 and title_score(query, title) >= SAME_TITLE:
        return 0.65
    return 0.0


def find_mention(query: str, items: Iterable[tuple[K, str, str]]) -> K | None:
    """Best item for a handle; items are (key, title, code)."""
    best: tuple[float, K] | None = None
    for key, title, code in items:
        score = mention_score(query, title, code)
        if score and (best is None or score > best[0]):
            best = (score, key)
    return best[1] if best else None


# --- courses named in passing ("лаба 6 по физике") --------------------------------------------------

_ABOUT = re.compile(r"(?<!\w)(?:по|for|in|of)\s+(?=[^\W\d_])", re.IGNORECASE)
_CODE_LIKE = re.compile(r"(?<!\w)[^\W\d_]{2,8}[\s\-–.]?\d{2,5}[A-Za-zА-Яа-я]?(?!\w)")
_CASE_ENDING = re.compile(r"(?:а|я|у|ю|е|ы|и|о|ой|ей|ом|ем|ам|ям|ах|ях|ии|ию|ия|ью)?")
# "Встреча по проекту", "book for work": words that name no subject even if a course title contains them.
_NOT_SUBJECTS = ("проект", "работ", "практик", "план", "тем", "учеб", "дел", "задани", "экзамен", "project", "work", "practice", "plan", "study", "exam")


@lru_cache(maxsize=4096)
def _everyday(word: str) -> tuple[str, ...] | None:
    """"матану" and "проге" are the everyday names "матан" and "прога" in another case."""
    for alias, full in _aliases():
        if len(alias) != 1:
            continue
        name = alias[0]
        if word == name:
            return full
        stem = name[:-1] if name[-1] in "аяоеиыьй" else name
        if len(stem) >= 4 and word.startswith(stem) and _CASE_ENDING.fullmatch(word, len(stem)):
            return full
    return None


def _by_short_name(text: str, courses: Sequence[tuple[K, str, str]]) -> tuple[K, int, int] | None:
    """A name of one word that the user has given to a course, in any of its cases: "Матмех", "матмеху"."""
    names = {fold(title): key for key, title, _ in courses if _WORD.fullmatch(title) and len(title) <= 12}
    for m in _WORD.finditer(text):
        word = fold(m.group())
        for name, key in names.items():
            stem = name.rstrip("аяоеьйиыу") if len(name) > 4 else name
            if word == name or (len(stem) >= 4 and word.startswith(stem) and len(word) - len(stem) <= 2):
                return key, m.start(), m.end()
    return None


def course_in_text(text: str, courses: Sequence[tuple[K, str, str]], *, study: bool = False) -> tuple[K, int, int] | None:
    """The course a sentence is about, and where it says so. None when it is unclear or two courses fit equally well.

    A code counts anywhere, a name after "по", an everyday name such as "матан" on its own. With `study` the sentence
    is known to be about coursework, so a plain "физика" is enough as well.
    """
    if not courses:
        return None
    if hit := _by_short_name(text, courses):
        return hit
    for m in _CODE_LIKE.finditer(text):
        same = [k for k, _, code in courses if code.strip() and code_key(code) == code_key(m.group())]
        if len(same) == 1:
            return same[0], m.start(), m.end()

    words = list(_WORD.finditer(text))
    after = {m.end() for m in _ABOUT.finditer(text)}
    best: tuple[float, int, K, int, int] | None = None
    for i, first in enumerate(words):
        about = first.start() in after
        for size in (3, 2, 1) if about else (1,):
            run = words[i : i + size]
            if len(run) < size or any(text[a.end() : b.start()].strip(" -") for a, b in pairwise(run)):
                continue
            said = [fold(w.group()) for w in run]
            everyday = [_everyday(w) for w in said]
            if size == 1 and not everyday[0] and (len(said[0]) < 4 or said[0].startswith(_NOT_SUBJECTS)):
                continue
            if not about and not everyday[0] and not study:
                continue
            query = " ".join(part for w, full in zip(said, everyday, strict=True) for part in (full or (w,)))
            best_of: dict[K, tuple[float, int]] = {}  # a course may be listed under two names
            for n, (key, title, _) in enumerate(courses):
                best_of[key] = max(best_of.get(key, (0.0, 0)), (title_score(query, title), n))
            ranked = sorted(best_of.values(), reverse=True)
            score, n = ranked[0]
            if score < (SAME_TITLE if about or everyday[0] else 0.9) or (len(ranked) > 1 and score - ranked[1][0] < 0.05):
                continue
            if best is None or (score, size) > best[:2]:
                best = (score, size, courses[n][0], run[0].start(), run[-1].end())
    return best[2:] if best else None


_NICKNAMES = (
    (r"математическ\w+ анализ", "Матан"), (r"теори\w+ вероятност", "Теорвер"), (r"математическ\w+ статистик", "Матстат"), (r"линейн\w+ алгебр", "Линал"),
    (r"аналитическ\w+ геометри", "Ангем"), (r"дискретн\w+ математик", "Дискретка"), (r"дифференциальн\w+ уравнени", "Диффуры"), (r"теоретическ\w+ механик", "Термех"),
    (r"сопротивлени\w+ материал", "Сопромат"), (r"физическ\w+ культур", "Физра"), (r"операционн\w+ систем", "ОС"), (r"математическ\w+ логик", "Матлог"),
)  # fmt: skip


def nickname(title: str) -> str:
    """How people call a course with a long name: an everyday word, or the part before the dash. Empty when it is short anyway."""
    title = " ".join(title.split())
    if len(title) <= 18:
        return ""
    plain = fold(title)
    for pattern, name in _NICKNAMES:
        if re.search(pattern, plain):
            number = re.search(r"\s([IVX]{1,4}|[1-9])$", title)
            return f"{name} {number[1]}" if number else name
    head = re.split(r"\s+[—–-]\s+|:\s+|\s+(?:и|and|&|for|для)\s+|,\s+|\s+\(", title)[0].strip()
    return head if 4 <= len(head) <= 24 and len(head) < len(title) else ""
