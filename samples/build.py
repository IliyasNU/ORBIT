"""Generates the sample documents of a second-year computer science student, spring semester 2027.

    cd backend && uv run python ../samples/build.py

Teaching: 18 January – 30 April 2027 (14 numbered weeks), break 22–26 March, exams 3–14 May. Public holidays that fall
on weekdays: 8 March, 7 and 10 May. The university, the people and their addresses are invented; the books are real.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = Path(__file__).resolve().parent
STAMP = datetime(2027, 1, 11, 9, 0)

FONT_DIRS = (
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts/dejavu",
    "/Library/Fonts",
    "C:/Windows/Fonts",
)


def font(alias: str, *files: str) -> str:
    """Register the first font file that exists. All of them contain Cyrillic."""
    for name in files:
        for folder in FONT_DIRS:
            path = Path(folder) / name
            if path.exists():
                pdfmetrics.registerFont(TTFont(alias, str(path)))
                return alias
    raise SystemExit(f"No font with Cyrillic glyphs found; install DejaVu or Liberation fonts ({', '.join(files)})")


def freeze(path: Path) -> None:
    """Give archive members a fixed date, so rebuilding does not change files without a reason."""
    source = path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(source)) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            info = zipfile.ZipInfo(item.filename, STAMP.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = item.external_attr
            new.writestr(info, old.read(item.filename))


# --- 1. Data Structures and Algorithms — English PDF with tables -----------------------------------

DSA_WEEKS = [
    ("1", "Jan 18 – 22", "Course overview. Algorithm analysis and big-O notation", "Ch. 4", ""),
    ("2", "Jan 25 – 29", "Recursion and recurrence relations", "Ch. 5", ""),
    ("3", "Feb 1 – 5", "Arrays, singly and doubly linked lists", "Ch. 3", "HW1 due Wed"),
    ("4", "Feb 8 – 12", "Stacks, queues and deques", "Ch. 6", "Quiz 1 (Wed)"),
    ("5", "Feb 15 – 19", "Dynamic arrays and amortized analysis. Iterators", "Ch. 7", "HW2 due Wed"),
    ("6", "Feb 22 – 26", "Maps, hash functions and hash tables", "Ch. 10.1 – 10.2", "Quiz 2 (Wed)"),
    ("7", "Mar 1 – 5", "Trees and tree traversals", "Ch. 8", "HW3 due Wed"),
    ("8", "Mar 8 – 12", "Priority queues and heaps. No class on Mon, Mar 8 (public holiday)", "Ch. 9", "Midterm exam (Wed)"),
    ("9", "Mar 15 – 19", "Binary search trees and AVL trees", "Ch. 11.1 – 11.3", "HW4 due Wed"),
    ("", "Mar 22 – 26", "Spring break — no classes", "", ""),
    ("10", "Mar 29 – Apr 2", "Sorting: merge sort, quicksort and the lower bound", "Ch. 12", "Quiz 3 (Wed)"),
    ("11", "Apr 5 – 9", "Graphs: representations, BFS and DFS", "Ch. 14.1 – 14.3", "HW5 due Wed"),
    ("12", "Apr 12 – 16", "Shortest paths and minimum spanning trees", "Ch. 14.6 – 14.7", "Quiz 4 (Wed)"),
    ("13", "Apr 19 – 23", "Greedy algorithms and dynamic programming", "Ch. 13.4 – 13.5", "HW6 due Wed"),
    ("14", "Apr 26 – 30", "Tries and text search. Course review", "Ch. 13.3", "Project demo (Fri)"),
]


def dsa_pdf() -> None:
    regular = font("Body", "LiberationSans-Regular.ttf", "DejaVuSans.ttf", "arial.ttf")
    bold = font("Body-Bold", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf")
    pdfmetrics.registerFontFamily("Body", normal=regular, bold=bold, italic=regular, boldItalic=bold)
    base = ParagraphStyle("base", fontName=regular, fontSize=9.5, leading=13)
    small = ParagraphStyle("small", parent=base, fontSize=8.5, leading=11)
    title = ParagraphStyle("title", parent=base, fontName=bold, fontSize=17, leading=21, alignment=TA_CENTER)
    subtitle = ParagraphStyle("subtitle", parent=base, fontSize=11, leading=15, alignment=TA_CENTER, spaceAfter=10)
    h2 = ParagraphStyle("h2", parent=base, fontName=bold, fontSize=12, leading=16, spaceBefore=11, spaceAfter=4)

    def grid(rows: list[tuple[str, ...]], widths: list[float], *, spans: list[int] | None = None) -> Table:
        data = [[Paragraph(f"<b>{c}</b>" if i == 0 else c, small) for c in row] for i, row in enumerate(rows)]
        style = [
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9AA3AF")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8ECF3")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        for r in spans or []:
            style += [("SPAN", (2, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F6F1E3"))]
        return Table(data, colWidths=[w * mm for w in widths], repeatRows=1, style=TableStyle(style))

    info = Table(
        [
            [Paragraph(x, base) for x in row]
            for row in (
                ("<b>Instructor:</b> Dr. Aigerim Saparova", "<b>Teaching assistant:</b> Daniyar Omarov"),
                ("<b>Email:</b> a.saparova@apu.example", "<b>Email:</b> d.omarov@apu.example"),
                ("<b>Office:</b> 7.315", "<b>Credits:</b> 8 ECTS"),
                ("<b>Office hours:</b> Tue 14:00–15:30, Thu 16:00–17:00", "<b>Prerequisite:</b> CSCI 151 with a grade of C or higher"),
            )
        ],
        colWidths=[88 * mm, 88 * mm],
        style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]),
    )
    story = [
        Paragraph("Astana Polytechnic University · School of Engineering and Digital Sciences", ParagraphStyle("c", parent=small, alignment=TA_CENTER)),
        Spacer(1, 4),
        Paragraph("CSCI 235 — Data Structures and Algorithms", title),
        Paragraph("Course syllabus · Spring 2027 (January 18 – April 30, 2027)", subtitle),
        info,
        Paragraph("Class meetings", h2),
        grid(
            [
                ("Session", "Days", "Time", "Room"),
                ("Lecture", "Mon, Wed", "09:00 – 10:15", "7.210"),
                ("Laboratory", "Fri", "10:30 – 11:45", "7.422"),
            ],
            [45, 40, 45, 46],
        ),
        Paragraph("Course description", h2),
        Paragraph(
            "The course studies how to organize data so that programs stay fast as problems grow. Students implement classic data "
            "structures in Java, learn to reason about running time and memory, and choose the right structure for a given task. "
            "By the end of the semester you will be able to analyse the complexity of an algorithm, implement lists, trees, hash "
            "tables and graphs from scratch, and defend your design decisions.",
            ParagraphStyle("j", parent=base, alignment=TA_JUSTIFY),
        ),
        Paragraph("Grading", h2),
        grid(
            [
                ("Component", "Weight", "Comments"),
                ("Homework", "25%", "Six assignments, the lowest score is dropped"),
                ("Quizzes", "10%", "Four short quizzes in the first 15 minutes of the lecture"),
                ("Lab work", "10%", "Checked by the teaching assistant during the lab"),
                ("Project", "15%", "Teams of two; proposal, code and demo"),
                ("Midterm exam", "15%", "Closed book, one handwritten sheet of notes is allowed"),
                ("Final exam", "25%", "Comprehensive, covers the whole course"),
                ("Total", "100%", ""),
            ],
            [45, 25, 106],
        ),
        Spacer(1, 4),
        Paragraph("Letter grades: A 95–100%, A- 90–94%, B+ 85–89%, B 80–84%, B- 75–79%, C+ 70–74%, C 65–69%, D 50–64%, F below 50%.", small),
        Paragraph("Assignments and deadlines", h2),
        Paragraph("Everything is submitted through the course page by 23:59 on the due date.", base),
        Spacer(1, 3),
        grid(
            [
                ("Assignment", "Topic", "Released", "Due", "Points"),
                ("HW1", "Complexity analysis and recursion", "Jan 20", "Wed, Feb 3", "50"),
                ("HW2", "Linked lists, stacks and queues", "Feb 3", "Wed, Feb 17", "100"),
                ("HW3", "Hash tables", "Feb 17", "Wed, Mar 3", "100"),
                ("HW4", "Trees and heaps", "Mar 3", "Wed, Mar 17", "100"),
                ("HW5", "Graph traversals", "Mar 17", "Wed, Apr 7", "100"),
                ("HW6", "Shortest paths and spanning trees", "Apr 7", "Wed, Apr 21", "100"),
                ("Project proposal", "One page: problem, data structures, plan", "Feb 24", "Fri, Mar 12", "20"),
                ("Project code", "Repository with tests and a README", "", "Fri, Apr 23", "80"),
            ],
            [34, 68, 24, 30, 20],
        ),
        Paragraph("Exams", h2),
        Paragraph("<b>Midterm exam:</b> Wednesday, March 10, 2027, 09:00–10:15, room 7.210. Covers weeks 1–7.", base),
        Paragraph("<b>Final exam:</b> Wednesday, May 5, 2027, 10:00–12:00, Main Hall 1.101.", base),
        Paragraph("Weekly schedule", h2),
        grid([("Week", "Dates", "Topic", "Reading", "Due / in class"), *DSA_WEEKS], [13, 30, 77, 26, 30], spans=[10]),
        Paragraph("Textbooks and resources", h2),
        ListFlowable(
            [
                ListItem(Paragraph(t, base))
                for t in (
                    "<b>Required:</b> Goodrich M. T., Tamassia R., Goldwasser M. H. <i>Data Structures and Algorithms in Java</i>, 6th ed. Wiley, 2014.",
                    "<b>Recommended:</b> Cormen T. H., Leiserson C. E., Rivest R. L., Stein C. <i>Introduction to Algorithms</i>, 4th ed. MIT Press, 2022.",
                    "<b>Recommended:</b> VisuAlgo, animated data structures: https://visualgo.net",
                )
            ],
            bulletType="bullet",
            start="•",
            leftIndent=12,
        ),
        Paragraph("Policies", h2),
        Paragraph(
            "Late submissions lose 10% per day for up to three days; after that the score is zero. Students whose attendance falls "
            "below 70% are not admitted to the final exam. The last day to drop the course without a W is January 29. Every student "
            "has one 48-hour extension that can be used without explanation before the deadline.",
            base,
        ),
        Paragraph(
            "Discussing ideas is encouraged, sharing code is not. A first violation results in zero for the assignment, a second one "
            "in F for the course. Requests for accommodations should be made by January 22.",
            base,
        ),
    ]  # fmt: skip

    def footer(canvas, doc) -> None:
        canvas.setFont(regular, 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(18 * mm, 10 * mm, "CSCI 235 · Spring 2027")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")

    SimpleDocTemplate(
        str(HERE / "syllabus-data-structures.pdf"), pagesize=A4, invariant=1, title="CSCI 235 Syllabus", author="APU",
        leftMargin=17 * mm, rightMargin=17 * mm, topMargin=15 * mm, bottomMargin=17 * mm,
    ).build(story, onFirstPage=footer, onLaterPages=footer)  # fmt: skip


# --- 2. Математический анализ II — formal Russian DOCX with nested tables --------------------------

CALCULUS_WEEKS = [
    ("1", "18.01–22.01", "Первообразная и неопределённый интеграл. Основные методы интегрирования", "Табличные интегралы, замена переменной", ""),
    ("2", "25.01–29.01", "Интегрирование рациональных, иррациональных и тригонометрических функций", "Метод неопределённых коэффициентов", ""),
    ("3", "01.02–05.02", "Определённый интеграл Римана. Формула Ньютона — Лейбница", "Вычисление определённых интегралов", ""),
    ("4", "08.02–12.02", "Геометрические и физические приложения определённого интеграла", "Площади, объёмы, длины дуг", "ИДЗ № 1"),
    ("5", "15.02–19.02", "Несобственные интегралы первого и второго рода", "Исследование на сходимость", ""),
    ("6", "22.02–26.02", "Числовые ряды. Признаки сходимости", "Признаки Даламбера и Коши", ""),
    ("7", "01.03–05.03", "Знакопеременные ряды. Абсолютная и условная сходимость", "Признак Лейбница", "ИДЗ № 2"),
    ("8", "08.03–12.03", "Функциональные последовательности и ряды. Равномерная сходимость", "8 марта — праздничный день", "Рубежный контроль 1"),
    ("9", "15.03–19.03", "Степенные ряды. Ряды Тейлора и Маклорена", "Радиус и область сходимости", ""),
    ("", "22.03–26.03", "Весенние каникулы, Наурыз — занятий нет", "Весенние каникулы, Наурыз — занятий нет", "Весенние каникулы, Наурыз — занятий нет"),
    ("10", "29.03–02.04", "Ряды Фурье", "Разложение функций в ряд Фурье", ""),
    ("11", "05.04–09.04", "Функции нескольких переменных. Предел и непрерывность", "Линии и поверхности уровня", "ИДЗ № 3"),
    ("12", "12.04–16.04", "Дифференцируемость. Частные производные, градиент, производная по направлению", "Частные производные сложных функций", "Коллоквиум"),
    ("13", "19.04–23.04", "Экстремумы функций нескольких переменных. Метод множителей Лагранжа", "Условный экстремум", "ИДЗ № 4"),
    ("14", "26.04–30.04", "Двойные интегралы. Обзор курса", "Замена переменных, полярные координаты", "Рубежный контроль 2"),
]


def calculus_docx() -> None:
    doc = Document()
    doc.core_properties.author, doc.core_properties.created, doc.core_properties.modified = "Кафедра математики", STAMP, STAMP
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = section.bottom_margin = Cm(1.8)

    def para(text: str, *, bold: bool = False, center: bool = False, size: int | None = None, after: int = 4) -> None:
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.bold = bold
        if size:
            run.font.size = Pt(size)
        p.paragraph_format.space_after = Pt(after)
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def fill(cell, text: str, *, bold: bool = False) -> None:
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = bold
        run.font.size = Pt(10)

    def table(rows: list[tuple[str, ...]], widths: list[float], parent=doc, *, header: bool = True):
        t = parent.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, row in enumerate(rows):
            for j, text in enumerate(row):
                fill(t.cell(i, j), text, bold=header and i == 0)
                t.cell(i, j).width = Cm(widths[j])
        return t

    def section(title: str) -> None:
        doc.add_heading(title, level=1)

    para("Министерство науки и высшего образования Республики Казахстан", center=True)
    para("НАО «Астанинский политехнический университет»", center=True, bold=True)
    para("Школа естественных наук. Кафедра высшей математики", center=True, after=14)
    para("УТВЕРЖДЕНО\nна заседании кафедры, протокол № 6 от 28.12.2026", after=16)
    para("СИЛЛАБУС ДИСЦИПЛИНЫ", center=True, bold=True, size=14, after=2)
    para("«МАТЕМАТИЧЕСКИЙ АНАЛИЗ II»", center=True, bold=True, size=16, after=2)
    para("Образовательная программа 6B06102 «Компьютерные науки», 2 курс", center=True)
    para("Весенний семестр 2026–2027 учебного года", center=True, after=12)

    section("1. Общая информация")
    rows = [
        ("Код дисциплины", "MATH 162"),
        ("Название дисциплины", "Математический анализ II"),
        ("Количество кредитов", "6 ECTS (180 академических часов)"),
        ("Период обучения", "18.01.2027 – 30.04.2027"),
        ("Преподаватель", "Ахметова Гульнара Кайратовна, к.ф.-м.н., ассоциированный профессор"),
        ("Контакты", "g.akhmetova@apu.example, кабинет 3.218"),
        ("Часы консультаций", "среда 15:00–16:30, кабинет 3.218"),
        ("Время и место занятий", ""),
        ("Пререквизиты", "Математический анализ I, Линейная алгебра"),
    ]
    info = table(rows, [5.2, 11.8], header=False)
    for i in range(len(rows)):
        fill(info.cell(i, 0), rows[i][0], bold=True)
    meetings = info.cell(7, 1)
    inner = meetings.add_table(rows=4, cols=4)
    inner.style = "Table Grid"
    for i, row in enumerate(
        [
            ("Вид занятия", "День недели", "Время", "Аудитория"),
            ("Лекция", "Вторник", "09:00–10:15", "3.104"),
            ("Лекция", "Четверг", "09:00–10:15", "3.104"),
            ("Практическое занятие", "Среда", "13:30–14:45", "3.207"),
        ]
    ):
        for j, text in enumerate(row):
            fill(inner.cell(i, j), text, bold=i == 0)
    meetings.add_paragraph()

    section("2. Описание дисциплины")
    doc.add_paragraph(
        "Дисциплина продолжает курс «Математический анализ I» и охватывает интегральное исчисление функций одной переменной, "
        "теорию числовых и функциональных рядов и дифференциальное исчисление функций нескольких переменных. Полученные знания "
        "необходимы для изучения теории вероятностей, физики и методов машинного обучения."
    )
    para("Результаты обучения. После изучения дисциплины студент сможет:", bold=False)
    for text in (
        "вычислять неопределённые, определённые и несобственные интегралы и применять их к задачам геометрии и физики;",
        "исследовать сходимость числовых и функциональных рядов, раскладывать функции в степенные ряды и ряды Фурье;",
        "находить частные производные, градиент и экстремумы функций нескольких переменных.",
    ):
        doc.add_paragraph(text, style="List Bullet")

    section("3. Политика оценивания")
    grade = table(
        [
            ("Вид контроля", "Форма", "Вес, %"),
            ("Текущий контроль", "Индивидуальные домашние задания (4)", "20"),
            ("Текущий контроль", "Коллоквиум", "10"),
            ("Рубежный контроль 1", "Письменная работа", "15"),
            ("Рубежный контроль 2", "Письменная работа", "15"),
            ("Итоговый контроль", "Экзамен", "40"),
            ("Итого", "Итого", "100"),
        ],
        [5.5, 8.5, 3],
    )
    grade.cell(1, 0).merge(grade.cell(2, 0))
    fill(grade.cell(1, 0), "Текущий контроль")
    grade.cell(6, 0).merge(grade.cell(6, 1))
    fill(grade.cell(6, 0), "Итого", bold=True)
    para("", after=2)
    para("Шкала оценок", bold=True)
    table(
        [
            ("Буквенная оценка", "A", "A-", "B+", "B", "B-", "C+", "C", "D", "F"),
            ("Процентное содержание", "95–100", "90–94", "85–89", "80–84", "75–79", "70–74", "65–69", "50–64", "0–49"),
        ],
        [4, 1.5, 1.4, 1.4, 1.4, 1.4, 1.4, 1.4, 1.4, 1.4],
    )

    section("4. График контрольных мероприятий")
    table(
        [
            ("№", "Вид работы", "Тема", "Срок сдачи / дата проведения", "Время и место"),
            ("1", "ИДЗ № 1", "Неопределённый интеграл", "09.02.2027", "до 23:59, LMS"),
            ("2", "ИДЗ № 2", "Определённый и несобственный интеграл", "02.03.2027", "до 23:59, LMS"),
            ("3", "Рубежный контроль 1", "Темы 1–7 недель", "11.03.2027", "09:00–10:15, ауд. 3.104"),
            ("4", "ИДЗ № 3", "Числовые и функциональные ряды", "06.04.2027", "до 23:59, LMS"),
            ("5", "Коллоквиум", "Ряды", "14.04.2027", "13:30–14:45, ауд. 3.207"),
            ("6", "ИДЗ № 4", "Функции нескольких переменных", "22.04.2027", "до 23:59, LMS"),
            ("7", "Рубежный контроль 2", "Темы 8–14 недель", "29.04.2027", "09:00–10:15, ауд. 3.104"),
            ("8", "Экзамен", "Весь курс", "12.05.2027", "10:00–12:30, ауд. 1.101"),
        ],
        [0.9, 3.8, 5.2, 3.6, 4],
    )

    section("5. Календарно-тематический план")
    plan = table(
        [("Неделя", "Даты", "Тема лекций", "Практические занятия", "Контроль"), *CALCULUS_WEEKS],
        [1.6, 2.6, 6.4, 4.4, 2.6],
    )
    plan.cell(10, 2).merge(plan.cell(10, 4))
    fill(plan.cell(10, 2), "Весенние каникулы, Наурыз — занятий нет")

    section("6. Литература")
    para("Основная литература:", bold=True)
    for text in (
        "Зорич В. А. Математический анализ. Часть I. — 10-е изд. — М.: МЦНМО, 2019. — 576 с.",
        "Фихтенгольц Г. М. Курс дифференциального и интегрального исчисления. Т. 2. — СПб.: Лань, 2021. — 800 с.",
        "Демидович Б. П. Сборник задач и упражнений по математическому анализу. — М.: АСТ, 2020. — 624 с.",
    ):
        doc.add_paragraph(text, style="List Number")
    para("Дополнительная литература:", bold=True)
    for text in (
        "Кудрявцев Л. Д. Краткий курс математического анализа. Т. 1. — М.: Физматлит, 2018. — 444 с.",
        "Stewart J. Calculus: Early Transcendentals. — 9th ed. — Cengage, 2020. — 1421 p.",
    ):
        doc.add_paragraph(text, style="List Bullet")

    section("7. Политика дисциплины")
    for text in (
        "Работы, сданные после срока, оцениваются с понижением на 10 % за каждый день, но не более чем на 50 %.",
        "Студенты, посетившие менее 70 % занятий, к экзамену не допускаются.",
        "Рубежный контроль, пропущенный по болезни, можно пересдать в течение двух недель при наличии справки.",
        "Регистрация на дисциплину и отказ от неё возможны до 29.01.2027.",
        "Списывание и плагиат ведут к аннулированию результата.",
    ):
        doc.add_paragraph(text, style="List Bullet")

    numbering = OxmlElement("w:p")
    doc.element.body.insert(-1, numbering)
    path = HERE / "syllabus-calculus.docx"
    doc.save(str(path))
    freeze(path)


# --- 3. Физика II — Russian PDF, prose and lists ---------------------------------------------------


def physics_pdf() -> None:
    regular = font("Serif", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf", "times.ttf")
    bold = font("Serif-Bold", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf", "timesbd.ttf")
    pdfmetrics.registerFontFamily("Serif", normal=regular, bold=bold, italic=regular, boldItalic=bold)
    base = ParagraphStyle("base", fontName=regular, fontSize=10, leading=14.5, alignment=TA_JUSTIFY, spaceAfter=5)
    title = ParagraphStyle("title", parent=base, fontName=bold, fontSize=18, leading=23, alignment=TA_CENTER, spaceAfter=2)
    under = ParagraphStyle("under", parent=base, alignment=TA_CENTER, spaceAfter=3)
    h2 = ParagraphStyle("h2", parent=base, fontName=bold, fontSize=12.5, leading=17, spaceBefore=9, spaceAfter=4)

    def bullets(items: list[str], kind: str = "bullet") -> ListFlowable:
        extra = {"bulletType": "bullet", "start": "•"} if kind == "bullet" else {"bulletType": "1", "bulletFormat": "%s."}
        style = ParagraphStyle("li", parent=base, spaceAfter=2)
        return ListFlowable(
            [ListItem(Paragraph(t, style)) for t in items], leftIndent=16, bulletFontName=regular, bulletFontSize=10, **extra
        )

    story = [
        Paragraph("Астанинский политехнический университет", under),
        Paragraph("Физика II", title),
        Paragraph("Программа курса PHYS 162 · весенний семестр 2027 года", under),
        Paragraph("Электричество и магнетизм, волновая и квантовая оптика · 6 кредитов ECTS", under),
        Spacer(1, 6),
        Paragraph("Кто ведёт курс", h2),
        Paragraph(
            "Лектор — Ким Виктор Сергеевич, PhD, доцент кафедры физики. Почта: v.kim@apu.example. Приём студентов по вторникам с 13:00 "
            "до 14:30 в кабинете 5.214, в остальное время по договорённости. Лабораторными занятиями руководит Асель Тулегенова "
            "(a.tulegenova@apu.example).",
            base,
        ),
        Paragraph("Когда и где", h2),
        bullets(
            [
                "Лекции: понедельник, 15:00–16:15, аудитория 5.103",
                "Практические занятия: пятница, 12:00–13:15, аудитория 5.207",
                "Лабораторные занятия: четверг, 15:00–17:45, лаборатория 5.012",
            ]
        ),
        Paragraph(
            "Занятия начинаются 18 января и заканчиваются 30 апреля 2027 года. На каникулах с 22 по 26 марта и в праздничный день "
            "8 марта занятий нет.",
            base,
        ),
        Paragraph("Как складывается оценка", h2),
        Paragraph(
            "Итоговая оценка состоит из лабораторных работ (25 %), домашних заданий (15 %), двух контрольных работ (20 %), "
            "промежуточного экзамена (15 %) и итогового экзамена (25 %). Худший результат по домашним заданиям не учитывается.",
            base,
        ),
        Paragraph(
            "За каждый день просрочки оценка за отчёт или домашнее задание снижается на 10 %, работы позже чем через неделю не "
            "принимаются. Студент, пропустивший больше 30 % занятий без уважительной причины, не допускается к итоговому экзамену.",
            base,
        ),
        Paragraph("Лабораторные работы", h2),
        Paragraph(
            "За семестр нужно выполнить пять работ. Каждая оценивается в 20 баллов: допуск, измерения, отчёт. Отчёты сдаются через "
            "LMS до 23:59.",
            base,
        ),
        bullets(
            [
                "Лабораторная работа № 1 «Исследование электростатического поля» — отчёт до 11 февраля",
                "Лабораторная работа № 2 «Измерение сопротивлений мостом Уитстона» — отчёт до 25 февраля",
                "Лабораторная работа № 3 «Магнитное поле соленоида» — отчёт до 18 марта",
                "Лабораторная работа № 4 «Электромагнитная индукция и самоиндукция» — отчёт до 8 апреля",
                "Лабораторная работа № 5 «Кольца Ньютона» — отчёт до 22 апреля",
            ]
        ),
        Paragraph("Домашние задания", h2),
        Paragraph(
            "Пять домашних заданий по 8–10 задач из сборника Иродова сдаются на практическом занятии в 12:00: 5 февраля, 19 февраля, "
            "12 марта, 9 апреля и 23 апреля.",
            base,
        ),
        Paragraph("Контрольные работы и экзамены", h2),
        Paragraph(
            "Контрольная работа № 1 (электростатика и постоянный ток) пройдёт на практическом занятии 26 февраля в 12:00, контрольная "
            "работа № 2 (колебания, волны, геометрическая оптика) — 16 апреля в 12:00. Продолжительность каждой 75 минут.",
            base,
        ),
        Paragraph(
            "Промежуточный экзамен состоится в понедельник, 15 марта, в 15:00 в аудитории 5.103 и продлится 75 минут. Итоговый "
            "экзамен назначен на четверг, 6 мая 2027 года, с 14:00 до 16:00, аудитория 1.101. С собой нужны калькулятор и "
            "студенческий билет.",
            base,
        ),
        Paragraph("Темы по неделям", h2),
        bullets(
            [
                "Электрический заряд. Закон Кулона. Напряжённость поля (18–22 января)",
                "Теорема Гаусса. Потенциал (25–29 января)",
                "Проводники и диэлектрики. Конденсаторы (1–5 февраля)",
                "Постоянный ток. Законы Ома и Кирхгофа (8–12 февраля)",
                "Магнитное поле. Сила Лоренца. Закон Био — Савара — Лапласа (15–19 февраля)",
                "Теорема о циркуляции. Магнитное поле в веществе (22–26 февраля)",
                "Электромагнитная индукция. Индуктивность (1–5 марта)",
                "Колебательный контур. Переменный ток (8–12 марта)",
                "Повторение и промежуточный экзамен (15–19 марта)",
                "Уравнения Максвелла. Электромагнитные волны (29 марта – 2 апреля)",
                "Геометрическая оптика (5–9 апреля)",
                "Интерференция света (12–16 апреля)",
                "Дифракция и поляризация (19–23 апреля)",
                "Тепловое излучение и фотоэффект. Обзор курса (26–30 апреля)",
            ],
            "number",
        ),
        Paragraph("Что читать", h2),
        Paragraph(
            "Основные учебники: Савельев И. В. Курс общей физики. Т. 2: Электричество и магнетизм. Волны. Оптика. — СПб.: Лань, 2022; "
            "Иродов И. Е. Задачи по общей физике. — М.: Лаборатория знаний, 2021.",
            base,
        ),
        Paragraph(
            "Дополнительно: Сивухин Д. В. Общий курс физики. Т. 3: Электричество. — М.: Физматлит, 2018; лекции Уолтера Левина "
            "«Electricity and Magnetism» (https://ocw.mit.edu/courses/8-02x-physics-ii-electricity-magnetism-spring-2019/).",
            base,
        ),
    ]  # fmt: skip

    def footer(canvas, doc) -> None:
        canvas.setFont(regular, 8)
        canvas.drawCentredString(A4[0] / 2, 11 * mm, str(doc.page))

    SimpleDocTemplate(
        str(HERE / "syllabus-physics.pdf"), pagesize=A4, invariant=1, title="Физика II", author="Кафедра физики",
        leftMargin=25 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
    ).build(story, onFirstPage=footer, onLaterPages=footer)  # fmt: skip


# --- 4. Academic Writing — English Markdown, week-based deadlines ----------------------------------

WRITING_MD = """\
# WCS 210: Academic Writing — Histories of Kazakhstan

**Spring 2027** · 6 ECTS credits · Tuesday and Thursday, 10:30–11:45, Room 8.305

**Instructor:** Dr. Thomas Reed (t.reed@apu.example)
**Office hours:** Wednesday 13:00–14:30, Room 8.127, or by appointment

## About the course

This is a reading-heavy writing seminar. We use the history of Kazakhstan, from the steppe khanates to independence, as
the material for learning how scholars argue: how they pose a question, weigh sources, answer other historians and build
a paper that somebody wants to finish. You will read 40–60 pages a week and write almost every week.

## Calendar

The semester runs from January 18 to April 30, 2027. Week 1 begins on Monday, January 18. Spring break (March 22–26) is
not a numbered week, so Week 10 begins on March 29.

| Week | Theme | Reading for the week |
|------|-------|----------------------|
| 1 | What counts as a historical question? | *They Say / I Say*, Introduction and ch. 1 |
| 2 | Nomads and states: the Kazakh Khanate | Olcott, *The Kazakhs*, ch. 1–2 |
| 3 | The steppe frontier | Khodarkovsky, *Russia's Steppe Frontier*, ch. 1 |
| 4 | Reading a primary source | Valikhanov, selected travel notes (handout) |
| 5 | Resettlement and land | Olcott, *The Kazakhs*, ch. 4 |
| 6 | Structuring an argument | *They Say / I Say*, ch. 4–6 |
| 7 | 1916 and the Alash movement | Olcott, *The Kazakhs*, ch. 6 |
| 8 | Sedentarization | Cameron, *The Hungry Steppe*, Introduction and ch. 1 |
| 9 | Famine and memory | Cameron, *The Hungry Steppe*, ch. 4–5 |
| 10 | Finding and evaluating sources | Booth et al., *The Craft of Research*, ch. 5–6 |
| 11 | Survivors' voices | Shayakhmetov, *The Silent Steppe*, part 1 |
| 12 | Virgin Lands | Pohl, "The Planet of One Hundred Languages" |
| 13 | Revising for a reader | *The Craft of Research*, ch. 14 |
| 14 | December 1986 and independence | Student presentations |

## Assignments

Unless a different time is given, written work is due on **Friday at 18:00** of the week shown, on Moodle.

1. **Source analysis** (600 words) — due Week 4
2. **Essay 1: Whose frontier?** (1200 words)
   - full draft for peer review — due Week 6
   - final version — due Week 7
3. **Annotated bibliography** (8 sources) — due Week 10
4. **Research paper** (2500–3000 words)
   - proposal — due Week 9
   - full draft — due Week 12
   - final version — due Week 14
5. **Reading responses** (250 words each) are due before class on Tuesday in weeks 2, 3, 5, 8, 9, 11 and 13. The two lowest
   scores are dropped.
6. **Presentation** of your research, 10 minutes — in class, Week 14, Thursday

There is no final exam in this course.

## Grading

- Participation and peer review: 10%
- Reading responses: 15%
- Source analysis: 10%
- Essay 1: 20%
- Annotated bibliography: 10%
- Research paper: 25%
- Presentation: 10%

A = 90–100%, B = 80–89%, C = 70–79%, D = 60–69%. To pass the course you need at least 60% overall.

## Policies

**Late work.** A paper loses 5% for every day it is late. Drafts handed in after the peer review session earn no credit.
**Attendance.** More than four absences lower the final grade by one letter; at 30% missed classes you fail the course.
**AI tools.** You may use them to find sources and check grammar if you say so in a note. The argument must be yours.
**Add/drop** ends on January 29; the withdrawal deadline is March 19.

## Books

Required:

- Graff, G., & Birkenstein, C. *They Say / I Say: The Moves That Matter in Academic Writing*. 6th ed. W. W. Norton, 2024.
- Olcott, M. B. *The Kazakhs*. 2nd ed. Hoover Institution Press, 1995.
- Cameron, S. *The Hungry Steppe: Famine, Violence, and the Making of Soviet Kazakhstan*. Cornell University Press, 2018.

Recommended:

- Booth, W. C., Colomb, G. G., Williams, J. M., et al. *The Craft of Research*. 5th ed. University of Chicago Press, 2024.
- Shayakhmetov, M. *The Silent Steppe: The Memoir of a Kazakh Nomad under Stalin*. Overlook Press, 2007.
- [Purdue Online Writing Lab](https://owl.purdue.edu/owl/research_and_citation/chicago_manual_17th_edition/), Chicago style guide
"""


# --- 5. Теория вероятностей — plain Russian text ----------------------------------------------------

PROBABILITY_TXT = """\
MATH 321. ТЕОРИЯ ВЕРОЯТНОСТЕЙ И МАТЕМАТИЧЕСКАЯ СТАТИСТИКА
Весенний семестр 2027 г., 2 курс, специальность «Компьютерные науки»
Астанинский политехнический университет

Преподаватель: Жумабеков Ерлан Талгатович, PhD
Почта: e.zhumabekov@apu.example
Консультации: четверг 12:00-13:30, каб. 3.221
Кредиты: 6 ECTS

РАСПИСАНИЕ
Лекции     понедельник   10:30-11:45   ауд. 3.104
Семинары   среда         10:30-11:45   ауд. 3.207
Первое занятие 18 января, последнее 28 апреля. 8 марта и 22-26 марта занятий нет.

О КУРСЕ
Курс знакомит с вероятностными моделями и основами статистики: от комбинаторики и условной вероятности до проверки
гипотез и линейной регрессии. На семинарах решаем задачи, в проекте анализируем настоящие данные на Python.

ОЦЕНКА
Домашние задания ............ 20
Контрольная работа 1 ........ 15
Контрольная работа 2 ........ 15
Проект по анализу данных .... 15
Работа на семинарах ......... 5
Экзамен ..................... 30
Итого 100 баллов. Чтобы сдать курс, нужно набрать не меньше 50 баллов, из них не меньше 12 на экзамене.

ДОМАШНИЕ ЗАДАНИЯ
Сдаются в LMS до 23:59 указанного дня. Опоздание до суток - минус 20% оценки, позже не принимаются.
ДЗ 1   Комбинаторика и классическая вероятность           05.02
ДЗ 2   Условная вероятность, формула Байеса               19.02
ДЗ 3   Дискретные случайные величины                      05.03
ДЗ 4   Непрерывные распределения                          02.04
ДЗ 5   Оценки параметров и доверительные интервалы        16.04
ДЗ 6   Проверка гипотез                                   28.04

КОНТРОЛЬНЫЕ И ЭКЗАМЕН
Контрольная 1: 24 февраля (среда), 10:30, 75 минут, ауд. 3.207. Темы 1-5.
Контрольная 2: 21 апреля (среда), 10:30, 75 минут, ауд. 3.207. Темы 6-12.
Экзамен: 4 мая (вторник), 10:00-12:00, ауд. 3.104. Письменный, можно принести один лист А4 с формулами.

ПРОЕКТ
Команды по 2-3 человека. Тему и данные выбрать до 12 марта, готовый отчёт прислать до 23 апреля.
Защита проектов 26 апреля на лекции.

ТЕМЫ
Неделя 1. Случайные события. Классическое определение вероятности. Комбинаторика
Неделя 2. Условная вероятность. Независимость. Формула полной вероятности и формула Байеса
Неделя 3. Схема Бернулли. Предельные теоремы Муавра - Лапласа и Пуассона
Неделя 4. Дискретные случайные величины. Математическое ожидание и дисперсия
Неделя 5. Непрерывные случайные величины. Функция распределения и плотность
Неделя 6. Нормальное, показательное и равномерное распределения
Неделя 7. Совместные распределения. Ковариация и корреляция
Неделя 8. Закон больших чисел
Неделя 9. Центральная предельная теорема
Неделя 10. Выборка. Описательная статистика. Точечные оценки
Неделя 11. Метод максимального правдоподобия. Доверительные интервалы
Неделя 12. Проверка статистических гипотез. Критерий Стьюдента
Неделя 13. Критерий хи-квадрат. Непараметрические критерии
Неделя 14. Линейная регрессия. Обзор курса

ЛИТЕРАТУРА
Основная:
1. Гмурман В.Е. Теория вероятностей и математическая статистика. - М.: Юрайт, 2023. - 479 с.
2. Гмурман В.Е. Руководство к решению задач по теории вероятностей и математической статистике. - М.: Юрайт, 2023.
Дополнительная:
3. Ross S. A First Course in Probability. 10th ed. Pearson, 2019.
4. Seeing Theory, визуальное введение в вероятность: https://seeing-theory.brown.edu
"""


# --- weekly timetable: XLSX grid and ICS -----------------------------------------------------------

SLOTS = ["09:00–10:15", "10:30–11:45", "12:00–13:15", "13:30–14:45", "15:00–16:15", "16:30–17:45", "18:00–19:30"]
DAYS = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]
# (day, first slot, last slot, text)
GRID = [
    (0, 0, 0, "CSCI 235 Data Structures and Algorithms (лекция)\nауд. 7.210\nСапарова А."),
    (0, 1, 1, "Теория вероятностей (лекция)\nауд. 3.104\nЖумабеков Е.Т."),
    (0, 4, 4, "Физика II (лекция)\nауд. 5.103\nКим В.С."),
    (0, 6, 6, "Тренировка, зал «Арена»"),
    (1, 0, 0, "Мат. анализ II (лекция)\nауд. 3.104\nАхметова Г.К."),
    (1, 1, 1, "WCS 210 Academic Writing (семинар)\nауд. 8.305\nReed T."),
    (1, 5, 5, "Физическая культура\nспорткомплекс"),
    (2, 0, 0, "CSCI 235 Data Structures and Algorithms (лекция)\nауд. 7.210\nСапарова А."),
    (2, 1, 1, "Теория вероятностей (практика)\nауд. 3.207\nЖумабеков Е.Т."),
    (2, 3, 3, "Мат. анализ II (практика)\nауд. 3.207\nАхметова Г.К."),
    (3, 0, 0, "Мат. анализ II (лекция)\nауд. 3.104\nАхметова Г.К."),
    (3, 1, 1, "WCS 210 Academic Writing (семинар)\nауд. 8.305\nReed T."),
    (3, 4, 5, "Физика II (лаб.)\nлаб. 5.012\nТулегенова А."),
    (3, 6, 6, "Тренировка, зал «Арена»"),
    (4, 1, 1, "CSCI 235 Data Structures and Algorithms (лаб.)\nауд. 7.422\nОмаров Д."),
    (4, 2, 2, "Физика II (практика)\nауд. 5.207\nКим В.С."),
    (5, 1, 3, "Работа: смена в библиотеке"),
]


def timetable_xlsx() -> None:
    book = Workbook()
    book.properties.creator, book.properties.created, book.properties.modified = "Офис регистратора", STAMP, STAMP
    sheet = book.active
    sheet.title = "Расписание"
    thin = Side(style="thin", color="9AA3AF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    centre = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet["A1"] = "Расписание занятий. Весенний семестр 2026–2027 учебного года (18.01.2027 – 30.04.2027)"
    sheet["A1"].font = Font(bold=True, size=13)
    sheet.merge_cells("A1:G1")
    sheet["A2"] = "Студент: Айдана С., группа CS-23, 2 курс"
    sheet.merge_cells("A2:G2")
    header = 4
    for column, title in enumerate(["Время", *DAYS], start=1):
        cell = sheet.cell(header, column, title)
        cell.font, cell.alignment, cell.border = Font(bold=True), centre, border
        cell.fill = PatternFill("solid", fgColor="E8ECF3")
    for i, slot in enumerate(SLOTS):
        for column in range(1, len(DAYS) + 2):
            cell = sheet.cell(header + 1 + i, column)
            cell.alignment, cell.border = centre, border
        sheet.cell(header + 1 + i, 1, slot).font = Font(bold=True)
        sheet.row_dimensions[header + 1 + i].height = 62
    for day, first, last, text in GRID:
        sheet.cell(header + 1 + first, day + 2, text)
        if last > first:
            sheet.merge_cells(
                start_row=header + 1 + first, end_row=header + 1 + last, start_column=day + 2, end_column=day + 2
            )
    note = header + len(SLOTS) + 2
    sheet.cell(note, 1, "Каникулы: 22–26 марта. 8 марта — праздничный день, занятий нет.")
    sheet.merge_cells(start_row=note, end_row=note, start_column=1, end_column=7)
    sheet.column_dimensions["A"].width = 14
    for letter in "BCDEFG":
        sheet.column_dimensions[letter].width = 27
    path = HERE / "timetable.xlsx"
    book.save(path)
    freeze(path)


ICS_EVENTS = [
    # (title, kind, teacher, room, first dates of the series, start, end)
    ("CSCI 235 Data Structures and Algorithms", "Лекция", "Сапарова А.", "7.210", ["20270118", "20270120"], "0900", "1015"),
    ("CSCI 235 Data Structures and Algorithms", "Лабораторная", "Омаров Д.", "7.422", ["20270122"], "1030", "1145"),
    ("MATH 162 Математический анализ II", "Лекция", "Ахметова Г.К.", "3.104", ["20270119", "20270121"], "0900", "1015"),
    ("MATH 162 Математический анализ II", "Практика", "Ахметова Г.К.", "3.207", ["20270120"], "1330", "1445"),
    ("PHYS 162 Физика II", "Лекция", "Ким В.С.", "5.103", ["20270118"], "1500", "1615"),
    ("PHYS 162 Физика II", "Практика", "Ким В.С.", "5.207", ["20270122"], "1200", "1315"),
    ("PHYS 162 Физика II", "Лабораторная", "Тулегенова А.", "5.012", ["20270121"], "1500", "1745"),
    ("MATH 321 Теория вероятностей", "Лекция", "Жумабеков Е.Т.", "3.104", ["20270118"], "1030", "1145"),
    ("MATH 321 Теория вероятностей", "Практика", "Жумабеков Е.Т.", "3.207", ["20270120"], "1030", "1145"),
    ("WCS 210 Academic Writing", "Семинар", "Reed T.", "8.305", ["20270119", "20270121"], "1030", "1145"),
    ("Физическая культура", "Практика", "", "Спорткомплекс", ["20270119"], "1630", "1745"),
    ("Тренировка", "", "", "Зал «Арена»", ["20270118", "20270121"], "1800", "1930"),
    ("Работа: смена в библиотеке", "", "", "Библиотека", ["20270123"], "1030", "1445"),
]
CODES = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def timetable_ics() -> None:
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//APU//Registrar//RU", "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Весенний семестр 2027", "X-WR-TIMEZONE:Asia/Almaty",
        "BEGIN:VTIMEZONE", "TZID:Asia/Almaty", "BEGIN:STANDARD", "DTSTART:20240301T000000", "TZOFFSETFROM:+0600",
        "TZOFFSETTO:+0500", "TZNAME:+05", "END:STANDARD", "END:VTIMEZONE",
    ]  # fmt: skip
    holidays = {"MO": ["20270308", "20270322"], "TU": ["20270323"], "WE": ["20270324"], "TH": ["20270325"], "FR": ["20270326"]}
    for number, (title, kind, teacher, room, firsts, start, end) in enumerate(ICS_EVENTS, start=1):
        days = [CODES[datetime.strptime(d, "%Y%m%d").weekday()] for d in firsts]
        university = bool(kind)
        lines += [
            "BEGIN:VEVENT", f"UID:spring-2027-{number:02}@apu.example", "DTSTAMP:20270111T040000Z",
            f"DTSTART;TZID=Asia/Almaty:{firsts[0]}T{start}00", f"DTEND;TZID=Asia/Almaty:{firsts[0]}T{end}00",
            f"RRULE:FREQ=WEEKLY;BYDAY={','.join(days)};UNTIL=20270430T185959Z",
        ]  # fmt: skip
        excluded = [f"{d}T{start}00" for day in days for d in holidays.get(day, [])] if university else []
        if excluded:
            lines.append(f"EXDATE;TZID=Asia/Almaty:{','.join(excluded)}")
        lines.append(f"SUMMARY:{title}")
        if kind:
            lines.append(f"DESCRIPTION:{kind}" + (f"\\nПреподаватель: {teacher}" if teacher else ""))
        lines += [f"LOCATION:{room}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    folded: list[str] = []
    for line in lines:
        raw = line.encode()
        first = True
        while raw:
            size = 75 if first else 74
            while size < len(raw) and raw[size] & 0xC0 == 0x80:
                size -= 1
            folded.append(("" if first else " ") + raw[:size].decode())
            raw, first = raw[size:], False
    (HERE / "timetable.ics").write_text("\r\n".join(folded) + "\r\n", encoding="utf-8", newline="")


# --- learning roadmap ------------------------------------------------------------------------------

ROADMAP_MD = """\
# Backend-разработчик на Python

Цель: за полгода дойти от «умею писать скрипты» до стажировки бэкендером. Параллельно с учёбой в университете и буткемпом.

- Темп: 8 часов в неделю
- Старт: 11 января 2027
- Готовность к собеседованиям: 31 июля 2027

## Этап 1. База: Python и инструменты (до 14 февраля)

Закрыть пробелы и привыкнуть к нормальному рабочему процессу.

- [x] Повторить типы данных, функции, исключения (4 ч)
  - [Официальный учебник Python](https://docs.python.org/3/tutorial/)
- [x] Классы и протоколы, dataclasses (5 ч)
- [x] Git: ветки, merge, rebase, pull request (4 ч)
  - [Pro Git, главы 1–3](https://git-scm.com/book/ru/v2)
- [ ] Виртуальные окружения и uv, структура проекта (2 ч)
  - [Документация uv](https://docs.astral.sh/uv/)
- [ ] Командная строка Linux: процессы, права, ssh (4 ч)

## Этап 2. Как устроен веб (до 7 марта)

- [ ] HTTP: методы, статусы, заголовки, куки (3 ч)
  - [MDN: HTTP](https://developer.mozilla.org/ru/docs/Web/HTTP)
- [ ] REST и проектирование API (3 ч)
- [ ] Написать простой HTTP-сервер на сокетах (5 ч)
  - После: HTTP: методы, статусы, заголовки, куки
- [ ] JSON, сериализация, Pydantic (3 ч)

## Этап 3. Базы данных (до 11 апреля)

Самая важная часть: на собеседованиях спрашивают именно её.

- [ ] SQL: SELECT, JOIN, GROUP BY, подзапросы (8 ч)
  - [PostgreSQL Tutorial](https://www.postgresql.org/docs/current/tutorial.html)
  - [SQL-тренажёр](https://sql-ex.ru)
- [ ] Проектирование схемы и нормальные формы (4 ч)
- [ ] Индексы и планы запросов (4 ч)
  - [Use The Index, Luke](https://use-the-index-luke.com)
  - После: SQL: SELECT, JOIN, GROUP BY, подзапросы
- [ ] Транзакции и уровни изоляции (3 ч)
- [ ] SQLAlchemy 2.0 и миграции Alembic (8 ч)

## Этап 4. FastAPI: первый настоящий сервис (до 23 мая)

- [ ] Маршруты, зависимости, обработка ошибок (6 ч)
  - [FastAPI: руководство](https://fastapi.tiangolo.com/ru/tutorial/)
- [ ] Регистрация и вход: сессии, хеширование паролей, JWT (6 ч)
- [ ] Фоновые задачи и очереди (4 ч)
- [ ] Загрузка файлов и отдача статики (2 ч)
- [ ] Учебный проект: API трекера привычек (16 ч)
  - После: SQLAlchemy 2.0 и миграции Alembic
  - После: Маршруты, зависимости, обработка ошибок

## Этап 5. Качество и доставка (до 27 июня)

- [ ] Тесты на pytest: фикстуры, параметризация, моки (6 ч)
  - [Документация pytest](https://docs.pytest.org/)
- [ ] Линтеры, типы, pre-commit (2 ч)
- [ ] Docker и docker compose (5 ч)
  - [Docker: Get started](https://docs.docker.com/get-started/)
- [ ] CI на GitHub Actions (3 ч)
  - После: Тесты на pytest: фикстуры, параметризация, моки
- [ ] Развернуть сервис на VPS: nginx, HTTPS, логи (6 ч)

## Этап 6. Выход на рынок (до 31 июля)

- [ ] Алгоритмы: 40 задач на строки, хеш-таблицы, деревья (20 ч)
  - [LeetCode Study Plan](https://leetcode.com/studyplan/)
- [ ] Привести в порядок GitHub: README, скриншоты, описание (3 ч)
- [ ] Резюме и сопроводительное письмо (3 ч)
- [ ] Три пробных собеседования (4 ч)
- [ ] Откликнуться на 15 стажировок (6 ч)
"""


# --- personal project ------------------------------------------------------------------------------

PROJECT_MD = """\
# Qadam — мобильное приложение для пеших маршрутов по Астане

Приложение подбирает прогулку под время и настроение: маршрут, интересные точки по дороге и аудиорассказ на казахском,
русском или английском. Делаем вдвоём с Мадиной в свободное время, хотим успеть к летнему сезону.

**Релиз в Google Play:** 28 мая 2027
**Время на проект:** 6 часов в неделю
**Стек:** Flutter, Supabase, MapLibre

## 1. Исследование и дизайн — до 14 февраля

- [x] Собрать отзывы об аналогах (izi.TRAVEL, Komoot)
- [x] Провести 5 интервью с друзьями и туристами
- [ ] Нарисовать карту экранов
- [ ] Макеты основных экранов в Figma, 6 ч
- [ ] Проверить макеты на трёх людях

## 2. Прототип — до 14 марта

- [ ] Настроить проект Flutter и сборку на GitHub Actions, 3 ч
- [ ] Экран карты с текущим положением, 5 ч
- [ ] Схема данных в Supabase: маршруты, точки, рассказы, 3 ч
- [ ] Показ маршрута и точек на карте, 6 ч (после: Схема данных в Supabase)

## 3. Контент — до 11 апреля

- [ ] Выбрать 5 маршрутов: левый берег, старый центр, Ботанический сад, набережная, ЭКСПО
- [ ] Написать тексты для 30 точек, 10 ч
- [ ] Озвучить рассказы на трёх языках, 8 ч
- [ ] Получить разрешения на фотографии

## 4. Бета-версия — до 9 мая

- [ ] Проигрыватель аудио в фоне, 6 ч
- [ ] Офлайн-режим: загрузка маршрута заранее, 8 ч
- [ ] Прогулочный режим: подсказка, когда точка рядом, 6 ч
- [ ] Закрытое тестирование на 15 людях
- [ ] Исправить найденные ошибки

## 5. Релиз — до 28 мая

- [ ] Иконка, скриншоты и описание для Google Play, 4 ч
- [ ] Политика конфиденциальности
- [ ] Отправить на проверку до 21 мая
- [ ] Рассказать о приложении в университетском канале и у туристических блогеров
"""


NOTES_MD = """\
# Конспект: связные списки

Лекция третьей недели по Data Structures and Algorithms.

## Главная идея

Каждый узел хранит значение и ссылку на следующий узел. Элементы не лежат в памяти подряд, поэтому вставка в начало
стоит O(1), а доступ по индексу требует пройти список.

| Операция | Массив | Односвязный список | Двусвязный список |
|----------|--------|--------------------|-------------------|
| Доступ по индексу | O(1) | O(n) | O(n) |
| Вставка в начало | O(n) | O(1) | O(1) |
| Удаление известного узла | O(n) | O(n) | O(1) |

## Код с лекции

```java
Node<E> newest = new Node<>(value, head);
head = newest;
if (size == 0) tail = head;
size++;
```

## Что спросить на консультации

- [x] Зачем нужны фиктивные узлы в начале и в конце
- [ ] Почему ArrayList обычно быстрее, хотя вставка в середину у него O(n)
- [ ] Как развернуть односвязный список без дополнительной памяти

> На контрольной будет задача на поиск цикла: вспомнить алгоритм «черепаха и заяц».
"""


def main() -> None:
    dsa_pdf()
    calculus_docx()
    physics_pdf()
    timetable_xlsx()
    timetable_ics()
    for name, text in (
        ("syllabus-academic-writing.md", WRITING_MD),
        ("syllabus-probability.txt", PROBABILITY_TXT),
        ("roadmap-backend.md", ROADMAP_MD),
        ("project-qadam.md", PROJECT_MD),
        ("notes-linked-lists.md", NOTES_MD),
    ):
        (HERE / name).write_text(text, encoding="utf-8")
    for path in sorted(HERE.glob("*.*")):
        print(f"{path.name:34}{path.stat().st_size:>8}")


if __name__ == "__main__":
    main()
