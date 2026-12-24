from __future__ import annotations

import time as clock_time
from datetime import datetime

import pytest

from orbit.nlp.quick_add import parse_quick_add

NOW = datetime.fromisoformat("2027-01-18T10:00:00+05:00")  # Monday
COURSES = [
    ("calc", "Математический анализ II", "MATH 162"), ("dsa", "Data Structures and Algorithms", "CSCI 235"), ("phys", "Физика II", "PHYS 162"),
    ("prob", "Теория вероятностей", "MATH 321"), ("wcs", "Academic Writing", "WCS 210"),
]  # fmt: skip
PROJECTS = [("road", "Backend-разработчик"), ("qadam", "Qadam — приложение")]


def parse(text, **kw):
    return parse_quick_add(text, now=NOW, tz="Asia/Almaty", courses=COURSES, projects=PROJECTS, areas=[("health", "Здоровье")], **kw)


def summary(r) -> str:
    """Everything that was understood, in one readable line."""
    names = ("kind", "due_date", "due_time", "start_date", "window", "start", "end", "duration_min", "estimate_min", "priority", "tags", "course_id", "project_id", "area_id", "rrule")
    out = []
    for name in names:
        value = getattr(r, name)
        if value in (None, 0, [], "task", "any"):
            continue
        if name == "start_date" and value == r.due_date:
            out.append("that_day")
            continue
        if name in ("start", "end"):
            value = f"{value:%m-%dT%H:%M}"
        elif name == "due_time":
            value = f"{value:%H:%M}"
        out.append(f"{name.removesuffix('_id').removesuffix('_min')}={','.join(value) if isinstance(value, list) else value}")
    return " ".join(out)


@pytest.mark.parametrize(
    ("text", "title", "expected"),
    [
        # relative days
        ("сдать лабу завтра", "сдать лабу", "kind=lab due_date=2027-01-19"),
        ("Сдать завтра лабу по физике", "Сдать лабу по физике", "kind=lab due_date=2027-01-19 course=phys"),
        ("сегодня оплатить интернет", "оплатить интернет", "due_date=2027-01-18 that_day"),
        ("Прочитать главу 5 послезавтра", "Прочитать главу 5", "due_date=2027-01-20 that_day"),
        ("через 3 дня позвонить в деканат", "позвонить в деканат", "due_date=2027-01-21 that_day"),
        ("через неделю экзамен", "экзамен", "kind=exam due_date=2027-01-25"),
        ("на следующей неделе сдать эссе", "сдать эссе", "kind=assignment due_date=2027-01-31 start_date=2027-01-25"),
        ("отчёт до конца недели", "отчёт", "due_date=2027-01-24"),
        ("renew passport in 2 weeks", "renew passport", "due_date=2027-02-01 that_day"),
        ("Read chapter 12 by tomorrow", "Read chapter 12", "due_date=2027-01-19"),
        # a day to do it on, a day to have it done by, a part of the day
        ("позвонить маме завтра вечером", "позвонить маме", "due_date=2027-01-19 that_day window=evening"),
        ("послезавтра в 9 утра сдать анализы", "сдать анализы", "due_date=2027-01-20 due_time=09:00 that_day"),
        ("Вечером вынести мусор", "Вынести мусор", "due_date=2027-01-18 that_day window=evening"),
        ("завтра вечером в 7 ужин с Айгерим", "ужин с Айгерим", "due_date=2027-01-19 due_time=19:00 that_day"),
        ("call mom tomorrow evening", "call mom", "due_date=2027-01-19 that_day window=evening"),
        ("tonight take out the trash", "take out the trash", "due_date=2027-01-18 that_day window=evening"),
        ("купить подарок до пятницы", "купить подарок", "due_date=2027-01-22"),
        ("завтра до 18:00 забрать посылку", "забрать посылку", "due_date=2027-01-19 due_time=18:00"),
        ("Сдать отчёт в пятницу в 18:00", "Сдать отчёт", "due_date=2027-01-22 due_time=18:00"),
        ("на завтра купить торт", "купить торт", "due_date=2027-01-19"),
        ("в конце месяца сверить счета", "сверить счета", "due_date=2027-01-31"),
        ("разобрать конспект по физике завтра днём", "разобрать конспект по физике", "due_date=2027-01-19 window=day course=phys"),
        # weekdays
        ("в пятницу забрать справку", "забрать справку", "due_date=2027-01-22 that_day"),
        ("Повторить главы 1-3 к пятнице", "Повторить главы 1-3", "due_date=2027-01-22"),
        ("submit report by monday", "submit report", "due_date=2027-01-25"),
        ("next fri call the bank", "call the bank", "due_date=2027-01-29 that_day"),
        ("лаба пт", "лаба", "kind=lab due_date=2027-01-22"),
        # explicit dates and times
        ("контрольная 15.02", "контрольная", "kind=quiz due_date=2027-02-15"),
        ("экзамен по физике 20 мая в 9:00", "экзамен по физике", "kind=exam due_date=2027-05-20 due_time=09:00 course=phys"),
        ("Submit HW3 on Feb 5, 11:59 pm", "Submit HW3", "kind=assignment due_date=2027-02-05 due_time=23:59"),
        ("5 may dentist 9:30", "dentist", "due_date=2027-05-05 due_time=09:30 that_day"),
        ("купить подарок маме к 8 марта", "купить подарок маме", "due_date=2027-03-08"),
        ("позвонить маме в 18:00", "позвонить маме", "due_date=2027-01-18 due_time=18:00 that_day"),
        ("Встретиться с Аней в пятницу в 18:00 у метро", "Встретиться с Аней у метро", "due_date=2027-01-22 due_time=18:00 that_day"),
        # estimates and priorities
        ("Лаба 3 по физике до пятницы 18:00 2ч !!", "Лаба 3 по физике", "kind=lab due_date=2027-01-22 due_time=18:00 estimate=120 priority=2 course=phys"),
        ("Сделать дз по @матан до среды 1.5 часа", "Сделать дз", "kind=assignment due_date=2027-01-20 estimate=90 course=calc"),
        ("Подготовиться к экзамену 1ч 30м !!!", "Подготовиться к экзамену", "estimate=90 priority=3"),
        ("essay draft tomorrow at 6pm 45m !high", "essay draft", "kind=assignment due_date=2027-01-19 due_time=18:00 estimate=45 priority=3"),
        ("эссе !высокий 90 мин", "эссе", "kind=assignment estimate=90 priority=3"),
        ("Study for the final exam by friday", "Study for the final exam", "due_date=2027-01-22"),
        # tags and mentions
        ("Купить молоко #дом завтра", "Купить молоко", "due_date=2027-01-19 that_day tags=дом"),
        ("Исправить #баг в логине", "Исправить баг в логине", "tags=баг"),
        ("quiz 3 @csci235 Feb 12 at 10:00", "quiz 3", "kind=quiz due_date=2027-02-12 due_time=10:00 course=dsa"),
        ("@Data Structures лаба 2 до 5 февраля", "лаба 2", "kind=lab due_date=2027-02-05 course=dsa"),
        ("конспект @fizika", "конспект", "course=phys"),
        ("выбрать хостинг @backend", "выбрать хостинг", "project=road"),
        ("@тервер решить 5 задач", "решить 5 задач", "course=prob"),
        ("анализы @здоровье", "анализы", "area=health"),
        ("прочитать @кто-то", "прочитать @кто-то", ""),
        # recurrence
        ("каждый день пить воду", "пить воду", "due_date=2027-01-18 that_day rrule=FREQ=DAILY"),
        ("каждую пятницу уборка", "уборка", "due_date=2027-01-22 that_day rrule=FREQ=WEEKLY;BYDAY=FR"),
        ("по будням зарядка в 7:30", "зарядка", "due_date=2027-01-19 due_time=07:30 that_day rrule=FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"),
        ("каждые 2 недели отчёт", "отчёт", "due_date=2027-01-18 that_day rrule=FREQ=WEEKLY;INTERVAL=2"),
        ("оплатить интернет каждое 15 число", "оплатить интернет", "due_date=2027-02-15 that_day rrule=FREQ=MONTHLY;BYMONTHDAY=15"),
        ("water plants every monday", "water plants", "due_date=2027-01-18 that_day rrule=FREQ=WEEKLY;BYDAY=MO"),
        # events
        ("завтра 14:00-15:30 встреча", "встреча", "kind=meeting start=01-19T14:00 end=01-19T15:30"),
        ("Созвон с командой завтра в 15:00", "Созвон с командой", "kind=meeting start=01-19T15:00 end=01-19T16:00"),
        ("Meeting with Tim tomorrow 2-3pm", "Meeting with Tim", "kind=meeting start=01-19T14:00 end=01-19T15:00"),
        ("зал 19:00-20:30", "зал", "kind=workout start=01-18T19:00 end=01-18T20:30"),
        ("по вторникам и четвергам английский 19:00-20:30", "английский", "kind=event start=01-19T19:00 end=01-19T20:30 rrule=FREQ=WEEKLY;BYDAY=TU,TH"),
        ("каждую пятницу до 30 апреля семинар 14:00-15:00", "семинар", "kind=class start=01-22T14:00 end=01-22T15:00 rrule=FREQ=WEEKLY;BYDAY=FR;UNTIL=20270430T185959Z"),
        ("вечеринка завтра 22:00-02:00", "вечеринка", "kind=event start=01-19T22:00 end=01-20T02:00"),
        ("экзамен 20 января 9:00-11:00", "экзамен", "kind=exam due_date=2027-01-20 due_time=09:00 duration=120"),
    ],
)  # fmt: skip
def test_phrases(text, title, expected):
    result = parse(text)
    assert (result.title, summary(result)) == (title, expected)
    assert result.type == ("event" if "start=" in expected.replace("start_date=", "") else "task")


@pytest.mark.parametrize(
    "text",
    [
        "Купить 2 тетради", "Прочитать главу 5", "Позвонить маме", "Read chapter 12", "Отчёт за сегодня", "Письмо от 3 марта", "Купить билеты на 15 марта",
        "Посмотреть «Завтра»", "10 минут тишины", "Пробежать 5 км за 30 мин", "Сдать отчёт!", "Black Friday deals", "Friday night dinner", "Купить iPhone 15",
        "Решить № 12.05, 12.06", "Скачать Python 3.12", "Вопросы 24/7", "Question 5 may be hard", "Окружающая среда", "В 5 классе было проще",
        "Daily report", "Выпить 2 л воды", "План на неделю", "Посмотреть 2 серии", "Sun cream", "Купить молоко 3.2%", "Ответить a.b@mail.example", "C# и F#",
    ],
)  # fmt: skip
def test_plain_sentences_stay_untouched(text):
    result = parse(text)
    assert (result.title, summary(result), result.tokens) == (text, "", [])


def test_title_is_never_empty():
    for text in ("завтра", "до пятницы 18:00", "#учёба", "!!", "@матан", "14:00-15:00"):
        assert parse(text).title == text
    assert parse("   ").title == ""


def test_tokens_point_at_the_phrases():
    text = "Лаба 3 до пятницы 18:00 2ч !! @матан #срочно"
    tokens = {t.field: (text[t.start : t.end], t.label) for t in parse(text).tokens}
    assert tokens == {
        "kind": ("Лаба 3", "лабораторная"), "due_date": ("до пятницы", "пт, 22 янв"), "due_time": ("18:00", "18:00"), "estimate_min": ("2ч", "2 ч"),
        "priority": ("!!", "средний"), "course_id": ("@матан", "Математический анализ II"), "tags": ("#срочно", "#срочно"),
    }  # fmt: skip
    english = parse("essay by friday", locale="en").tokens[-1]
    assert (english.field, english.label) == ("due_date", "Fri, Jan 22")


def test_token_offsets_count_like_javascript():
    text = "🎯 сдать завтра"
    token = parse(text).tokens[0]
    utf16 = text.encode("utf-16-le")
    assert utf16[token.start * 2 : token.end * 2].decode("utf-16-le") == "завтра"


def test_times_that_have_passed_move_to_tomorrow():
    assert summary(parse("позвонить в 9:00")) == "due_date=2027-01-19 due_time=09:00 that_day"
    assert parse("зарядка каждый день 7:00").due_date.isoformat() == "2027-01-19"


def test_it_keeps_up_with_typing():
    text = "Сделать отчёт по лабораторной работе №3 @физика до пятницы 18:00 2.5 часа !!! #срочно каждую неделю"
    many = [(f"c{i}", f"Курс номер {i} про что-нибудь длинное", f"ABC {100 + i}") for i in range(60)]
    best = 1.0
    for _ in range(5):  # the best of several rounds says how fast the parser is, not how busy the machine is
        started = clock_time.perf_counter()
        for _ in range(10):
            parse_quick_add(text, now=NOW, tz="Asia/Almaty", courses=[*many, *COURSES], projects=PROJECTS)
        best = min(best, (clock_time.perf_counter() - started) / 10)
    assert best < 0.01
