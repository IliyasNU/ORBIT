"""Names of coursework in Russian and English: what kind of work a phrase talks about and its number."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .dates import MONTHS_EN, MONTHS_RU, ORDINALS
from .text import DASH, roman

# family → (task kind, pattern). Order matters: the first pattern that matches at a position wins, so longer and
# more specific phrases ("final project", "lab report") come before the words they contain.
_FAMILIES: tuple[tuple[str, str, str], ...] = (
    (
        "presentation",
        "presentation",
        r"(?:(?:oral|final|group|poster|project|individual|team|student)\s+){0,4}presentations?|(?:(?:final|group|team|course)\s+){0,4}(?:project|poster|final)\s+(?:demos?|defen[cs]es?)"
        r"|demo\s+day|poster\s+session|защит\w+\s+(?:(?:группов\w+|итогов\w+|курсов\w+|лаб\w+\.?|индивидуальн\w+|командн\w+)\s+)?(?:проект\w*|работ\w*|курсов\w+|реферат\w*|диплом\w*|отч[её]т\w*)"
        r"|(?:(?:итогов\w+|группов\w+|финальн\w+|устн\w+)\s+)?(?:презентаци\w+|доклад(?:а|у|ом|е|ы|ов|ам|ах)?|выступлени\w+)|жоба\w*\s+қорғау\w*",
    ),
    (
        "lab",
        "lab",
        r"(?:отч[её]т\w*\s+(?:по|о)\s+)?(?:лаб(?:ораторн\w+)?\.?\s*(?:работ\w*|раб\.|практикум\w*|занят\w+)|лабораторн(?:ая|ую|ой|ые|ых|ым|ыми)|лабораторк\w+"
        r"|лаб(?:а|у|ы|е|ой|ам|ах)?|лр(?=\s*(?:№|-?\d)))|(?-i:ЛР)"
        r"|lab(?:oratory)?\s+(?:reports?|works?|assignments?|exercises?|sessions?|sheets?)|laborator(?:y|ies)|labs?|зертханалық\s+жұмыс\w*",
    ),
    (
        "essay",
        "assignment",
        r"(?:(?:argumentative|reflective|research|persuasive|analytical|comparative|critical|short|final|expository|source|in-class)\s+){0,4}essays?(?:\s+(?:outline|draft|plan|proposal))?"
        r"|(?:(?:research|term|position|response|reaction|reflection|short|final|seminar|analysis)\s+)+papers?(?:\s+(?:outline|draft|proposal))?|papers?(?=\s*#?\d|\s*\([^()]*(?:pages?|words)|\s+(?:is|are)\s+due)|papers(?=\s*$)|(?:(?<=first )|(?<=second )|(?<=third )|(?<=fourth )|(?<=each )|(?<=two )|(?<=three ))papers?"
        r"|(?:(?:paper|reading|article|chapter|weekly)\s+)+summar(?:y|ies)|(?:(?:case|policy|response|briefing)\s+)+memos?|memos?(?=\s*#?\d)"
        r"|(?:weekly\s+|reading\s+)?(?:reflections?|responses?)(?=\s*(?:#?\d|$|[(:,;.—–-]|due|papers?))|annotated\s+bibliograph(?:y|ies)|literature\s+review|book\s+review"
        r"|(?:first|second|rough|final|full|complete)\s+drafts?|drafts?(?=\s*#?\d)|thesis\s+statement|(?:writing\s+)?portfolios?|peer\s+reviews?"
        r"|(?:(?:аналитическ\w+|аргументативн\w+|итогов\w+)\s+)?эссе|реферат(?:а|у|ом|е|ы|ов)?|рецензи[яиюей]+|сочинени[еяйюм]+|портфолио",
    ),
    (
        "project",
        "project",
        r"(?:(?:final|term|group|course|capstone|team|semester|research|individual|mini)[\s-]+)*projects?(?:\s+(?:proposals?|reports?|milestones?|checkpoints?|plans?|drafts?|outlines?|phases?|parts?|updates?|submissions?))?"
        r"|(?:(?:группов\w+|итогов\w+|командн\w+|финальн\w+|индивидуальн\w+|исследовательск\w+|семестров\w+)\s+){0,4}(?:курсов\w+\s+)?проект(?:а|у|ом|е|ы|ов|ам|ах)?"
        r"|курсов\w+\s+(?:работ\w+|проект\w*)|курсов(?:ая|ую|ой|ик|ика|ые)|чек-?по[ий]нт\w*(?:\s+проект\w*)?|checkpoints?(?=\s*#?\d)"
        r"|курстық\s+(?:жұмыс|жоба)\w*|(?:(?:топтық|қорытынды|жеке)\s+){0,4}жоба(?:сы|ны|сын|лар|лары)?",
    ),
    (
        "midterm",
        "exam",
        r"(?:(?:online|written|oral|first|second)\s+)?mid[\s-]?(?:terms?|semester|sem)(?:\s+(?:exam(?:ination)?s?|tests?|assessments?))?|мидтерм\w*"
        r"|промежуточн\w+\s+(?:экзамен\w*|аттестаци\w+|контрол\w+|тест\w*)|рубежн\w+\s+(?:контрол\w+|аттестаци\w+|тест\w*|экзамен\w*)|рубежк\w+"
        r"|рк(?=\s*(?:№|-?\s?\d))"  # on its own "РК" is the Republic of Kazakhstan
        r"|end[\s-]?terms?(?:\s+(?:exam(?:ination)?s?|tests?|assessments?))?|(?:(?:first|second|1st|2nd|interim|mid-?term)\s+)?attestations?(?=\s*(?:#?\d|$|[|/,:;.()—–-]))|(?:1st|2nd)\s?att\b"
        r"|(?-i:СОЧ|ТЖБ|SAT)(?=\s*(?:№|-?\d|$|[|,:;.(—–-]))|суммативн\w+\s+оценивани\w+\s+за\s+(?:\w+\s+)?четверт\w+|межсессионн\w+\s+аттестаци\w+|контрольн\w+\s+точк\w+(?=\s*(?:№|\d))|(?-i:КТ|АБ|RK|МТ)(?=\s*(?:№|-?\s?\d))"
        r"|аралық\s+(?:бақылау|аттестаци|аттестатта|емтихан)\w*",
    ),
    (
        "final",
        "exam",
        r"(?:comprehensive\s+|cumulative\s+)?final\s+(?:exam(?:ination)?s?|tests?|assessments?)|(?:финальн\w+|итогов\w+)\s+(?:экзамен\w*|контрол\w+|аттестаци\w+|тест\w*)"
        r"|finals?(?=\s*(?:$|[|,:;.(—–-]|\d|is\b|will\b|on\b|at\b))|қорытынды\s+(?:бақылау|емтихан|аттестаци|аттестатта)\w*",
    ),
    (
        "exam",
        "exam",
        r"(?:(?:written|oral|state|take-?home)\s+)?exam(?:ination)?s?|(?:(?:письменн\w+|устн\w+|государственн\w+)\s+)?экзамен(?:а|у|ом|е|ы|ов|ам|ами|ах)?|экз(?=\.|\b)"
        r"|(?:диф(?:ференцированн\w+)?\.?\s*)?зач[её]т(?:а|у|ом|е|ы|ов)?|коллоквиум(?:а|у|ом|е|ы|ов)?|colloqui(?:um|a)|емтихан\w*|сынақ(?:тар)?|(?-i:ОСПЭ|ОСКЭ|OSCE|OSPE)",
    ),
    (
        "quiz",
        "quiz",
        r"(?:(?:reading|pop|weekly|online|vocabulary|short|moodle|in-class|map)\s+){0,4}quiz(?:zes)?|(?:(?:unit|chapter|class|in-class|progress|vocabulary|online)\s+)?tests?(?=\s*(?:#|№|\d|$|[|,:;.(—–-]|on\b|is\b|will\b|due\b|at\b))"
        r"|(?:мини-?)?контрольн\w+\s+(?:работ\w*|раб\.)|контрольн(?:ая|ую|ые)(?!\s+(?:сумм|вопрос|точк|цифр|групп|закуп|мероприят|недел|лист|панел|срок|карт|задани|провер))|к/р|(?-i:КР)(?=\s*(?:№|-?\d|$|[|,:;(—–-]))|кр(?=\s*(?:№|-?\d)|\s+по\s)|квиз(?:а|у|ом|е|ы|ов)?"
        r"|(?:(?:мини|онлайн|экспресс)-?\s?|итогов\w+\s+)?тест(?:а|у|ом|е|ы|ов|ам|ах|ирование|ирования|ированию)?|диктант(?:а|у|ы|ов)?|бақылау\s+жұмыс\w*|(?-i:СОР|БЖБ|SAU)(?=\s*(?:№|-?\d|$|[|,:;.(—–-]))|суммативн\w+\s+оценивани\w+\s+за\s+раздел\w*",
    ),
    (
        "homework",
        "assignment",
        r"home[\s-]?works?|hws?(?=\b|\d)|home\s+assignments?|(?:problem|exercise)\s+sets?|(?:(?:exercise|problem|homework)\s+)?sheets?(?=\s*#?\d)|p-?sets?(?=\b|\d)|ps(?=\s?#?\d)"
        r"|(?:письменн\w+\s+)?домашн\w+\s+(?:задани\w+|работ\w*|контрольн\w+)|домашк\w+|дз(?=\b|\d)|д/з|д\.\s?з\.|дом\.\s*(?:зад|раб)\w*\.?|үй\s+(?:тапсырма|жұмыс)\w*",
    ),
    (
        "srs",
        "assignment",
        r"сам(?:остоятельн\w+|\.)\s+раб(?:от\w*|\.)(?:\s+(?:студент\w*|обучающ\w+))?|(?-i:СРСП|СРС|СРОП|СРО)(?=\b|\d)|срсп?(?=\s*(?:№|-?\d))|независим\w+\s+работ\w+"
        r"|(?-i:СОӨЖ|ОСӨЖ|СӨЖ|БӨЖ)(?=\b|\d)|(?-i:SIWT|SIST|TSIS|IWST|IWSP|SIW|SIS|IWS)(?=\s*(?:#|№|-?\s?\d|$|[|/,:;.()—–-]))"
        r"|(?:students?\W{0,2}s?\s+)?independent\s+(?:study|work)(?:\s+of\s+(?:the\s+)?students?)?|(?:(?:студент\w*|алушы\w*)\s+)?өзіндік\s+жұмыс\w*",
    ),
    (
        "discussion",
        "assignment",
        r"discussion\s+(?:posts?|boards?|questions?)|forum\s+posts?",
    ),
    (
        "assignment",
        "assignment",
        r"(?:(?:programming|written|individual|group|coding|weekly|graded|practical)\s+){0,4}assignments?|coursework|worksheets?|case\s+stud(?:y|ies)|(?:graded\s+)?exercises?(?=\s*#?\d)"
        r"|(?-i:ИДЗ|РГР|ТР|РГЗ)(?=\b|\d)|(?:индивидуальн\w+|письменн\w+|практическ\w+|контрольн\w+|группов\w+|творческ\w+|расч[её]тн\w+)\s+(?:домашн\w+\s+)?задани\w+"
        r"|расч[её]тно-графическ\w+\s+(?:работ\w*|задани\w*)|типов\w+\s+расч[её]т\w*|практическ\w+\s+работ\w+|кейс(?:а|у|ом|е|ы|ов)?|задани(?:е|я|й|ю|ям|ях)|тапсырма(?:сы|ны|сын|лар|лары|ларды)?",
    ),
    ("report", "assignment", r"(?:(?:progress|technical|final|field|written)\s+){0,4}reports?(?=\s*(?:#?\d|$|[|,:;.(—–-]|(?:due|on|is|are|must|will|should)\b))|отч[её]т(?:а|у|ом|е|ы|ов)?"),
    (
        "reading",
        "reading",
        r"(?:required\s+|assigned\s+|weekly\s+)?readings?|чтени(?:е|я)",
    ),
)  # fmt: skip

KIND_OF = {family: kind for family, kind, _ in _FAMILIES}
_PARTS = ("report", "essay", "assignment")
_PATTERN = re.compile(
    r"(?<![\w/])(?:" + "|".join(f"(?P<{family}>{pattern})" for family, _, pattern in _FAMILIES) + r")(?![^\W\d_])",
    re.IGNORECASE,
)

# Graded parts of a course that are not separate pieces of work.
_PRESENCE = re.compile(
    r"\b(?:participation|attendance|engagement|class\s?work|in-class\s+work|посещаемост\w+|посещени\w+|активност\w+|участи\w+"
    r"|работ\w+\s+(?:на|в)\s+(?:заняти\w+|семинар\w+|аудитори\w+|пар\w+|класс\w+)|аудиторн\w+\s+работ\w+|(?:сабаққа\s+)?қатысу\w*|белсенділі\w+)\b",
    re.IGNORECASE,
)

_UNIT_AHEAD = (
    r"(?!\d|\s*%|[.:]\d|\s*(?:points?|pts|балл|pages?|стр|words?|слов|мин|min|hours?|hrs?|час|ч\b|weeks?|недел|days?|дн|шт|из\b|of\b|x\b|×"
    rf"|(?:{MONTHS_RU}|{MONTHS_EN})\b))"
)
_NUMBER_AFTER = re.compile(
    rf"\s*(?:\(?\s*(?:#|№|no\.?\s|n\.\s?|part\s+|part\.\s*|часть\s+)\s*|\s?[-–]?\s?)(?P<n>\d{{1,2}}|[IVXІХ]{{1,4}}\b){_UNIT_AHEAD}"
    rf"(?:\s*(?:{DASH}|…|\.\.\.?|\bto\b|\bthrough\b|\bпо\b)\s*(?:[^\W\d_]{{1,14}}\.?\s*)?(?:#|№)?\s*(?P<last>\d{{1,2}}){_UNIT_AHEAD})?",
    re.IGNORECASE,
)
_NUMBER_LIST = re.compile(rf"(?:\s*(?:,|&|\band\b|\bи\b)\s*(?:#|№)?\s*(\d{{1,2}}){_UNIT_AHEAD})", re.IGNORECASE)
_NUMBER_BEFORE = re.compile(
    rf"(?:(?P<ord>\b(?:{'|'.join(ORDINALS)})\w{{0,3}})|(?<![\w.,:/-])(?P<n>\d{{1,2}})\s?-?\s?(?:st|nd|rd|th|й|я|е|ый|ой|ая|ое|ую|го|[іы]?н?ш[іы]))\s+$"
    r"|(?<![\w.,:/-])(?P<bare>\d)-$",  # "1-аралық бақылау"
    re.IGNORECASE,
)
_COUNT_BEFORE = re.compile(
    r"(?:(?<![\w.,:/№#-])(\d{1,2})|\b(two|three|four|five|six|seven|eight|nine|ten|twelve|два|две|три|четыре|пять|шесть|семь|восемь|девять|десять|двенадцать))"
    r"\s+(?:[^\W\d_]+\s+)?$",
    re.IGNORECASE,
)
_COUNTS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
    "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10,
    "двенадцать": 12,
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Work:
    """A mention of coursework: "HW3", "Лабораторная работа № 2", "final exam"."""

    start: int
    end: int
    family: str
    kind: str
    numbers: tuple[int, ...] = ()
    count: int | None = None  # "3 quizzes"
    text: str = ""

    @property
    def number(self) -> int | None:
        return self.numbers[0] if len(self.numbers) == 1 else None


def find_work(text: str) -> list[Work]:
    out: list[Work] = []
    for m in _PATTERN.finditer(text):
        previous = out[-1] if out else None
        if previous and m.start() < previous.end:
            continue
        family = m.lastgroup or ""
        # `lastgroup` is the family because the patterns themselves have no named groups.
        start, end = m.start(), m.end()
        numbers: tuple[int, ...] = ()
        count = None
        after = _NUMBER_AFTER.match(text, end)
        if after:
            first = int(after["n"]) if after["n"].isdigit() else roman(after["n"])
            if first:
                end = after.end()
                numbers = (first,)
                if after["last"] and int(after["last"]) > first and int(after["last"]) - first < 20:
                    numbers = tuple(range(first, int(after["last"]) + 1))
                else:
                    while more := _NUMBER_LIST.match(text, end):
                        if int(more[1]) <= numbers[-1]:
                            break
                        numbers += (int(more[1]),)
                        end = more.end()
        if previous and family in _PARTS and not text[previous.end : start].strip():
            # "Lab 3 report", "Essay 2 draft": still the same piece of work.
            out[-1] = replace(previous, end=end, text=text[previous.start : end], numbers=previous.numbers or numbers)
            continue
        if not numbers:
            floor = previous.end if previous else 0
            before = _NUMBER_BEFORE.search(text, floor, start)
            if before:
                word = (before["ord"] or "").casefold()
                n = int(before["n"] or before["bare"]) if before["n"] or before["bare"] else next((v for k, v in ORDINALS.items() if word.startswith(k)), 0)
                if n:
                    numbers, start = (n,), before.start()
            elif counted := _COUNT_BEFORE.search(text, floor, start):
                count = int(counted[1]) if counted[1] else _COUNTS[counted[2].casefold()]
        out.append(Work(start, end, family, KIND_OF[family], numbers, count, text[start:end]))
    return out


# СРСП, СОӨЖ, SIST: hours with the teacher. What is handed in there is named after the label.
_CONSULTATION = re.compile(
    r"^\W*(?:(?-i:СРСП|СРОП|СРМП|СОӨЖ|ОСӨЖ|БОӨЖ|SIWT|SIST|TSIS|IWST|IWSP)|консультаци\w+|consultations?)(?:\b|(?=\d))\s*(?:№|#)?\s*(?:\d{1,2}(?:\s*[-–,]\s*\d{1,2})?)?\s*[.:)—–-]*\s*",
    re.IGNORECASE,
)


def after_consultation(text: str) -> str | None:
    """The rest of "СРСП 2. Приём СРС 1", or None when the text does not start with such a meeting."""
    m = _CONSULTATION.match(text)
    return text[m.end() :] if m else None


def is_presence(text: str) -> bool:
    """Participation, attendance and the like: a weight without pieces of work behind it."""
    return _PRESENCE.search(text) is not None


_EFFORT = re.compile(
    r"\b(?:подготов|готови|напис|напиш|дописа|изуч|выуч|разобра|разбор|прочита|дочита|читать|сделать\s+(?:презент|проект|сайт|отч)"
    r"|разработ|настро|собра\w*\s+(?:портфолио|шкаф|мебель)|убра|уборк|генеральн|ремонт|перевести\s+текст|оформ|составить|резюме|портфолио"
    r"|prepar|writ|draft|stud(?:y|ies)|learn|read\b|build|design|research|set\s*up|clean|tidy|organi[sz]e|refactor|résumé|resume\b|cv\b)",
    re.IGNORECASE,
)


def takes_effort(title: str) -> bool:
    """Whether a to-do sounds like more than a call or a purchase. Only decides which default length is assumed."""
    return _EFFORT.search(title) is not None


_SHORT_ANSWER = re.compile(
    r"\b(?:reading\s+)?(?:responses?|reactions?)(?:\s+(?:paper|post|note)s?)?\b|\b(?:discussion|forum|blog)\s+(?:post|question|thread)s?\b|\b(?:reflection|summary|abstract|annotation)\b"
    r"|\b(?:отклик|рецензи|аннотаци|рефлекси|реакци|краткий\s+(?:ответ|пересказ|конспект)|пост\s+(?:на|в)\s+форум)",
    re.IGNORECASE,
)


def is_short_answer(title: str) -> bool:
    """A page about a text is not an essay, although both are assignments."""
    return _SHORT_ANSWER.search(title) is not None
