"""Syllabi in styles that differ from the sample documents. They keep the parsers from learning the samples by heart."""

from __future__ import annotations

US_PLAIN = """\
CS 61B: Data Structures, Fall 2026
Prof. Maria Lopez, mlopez@school.example, office 412 Soda Hall
Lectures MWF 1:00-2:00 PM, 155 Dwinelle Hall. Discussion Th 3:30-4:30 PM.

Grading: homework 25%, 2 midterms (15% each), project 20%, final 25%.
There will be no extra credit. To pass you need at least 50% overall.

Important dates
Aug 26 - first day of class
9/7 Labor Day, no class
HW 1 due 9/11
HW 2 due 9/25
Midterm 1: 10/2, in class
HW 3 due 10/16
Last day to drop: 10/20
Midterm 2 - 11/6 in class
Project due 12/4 by 5pm
Final exam: Monday, December 14, 8:00-11:00 AM, location TBA
"""

RU_PROSE = """\
Программирование на языке C++
Осенний семестр 2026/2027 учебного года, 1 курс
Ведёт занятия доцент Орлова Мария Петровна (orlova@vuz.example).
Лекции по вторникам с 10:40 до 12:10 в аудитории 214, практика по четвергам с 12:40 до 14:10, компьютерный класс 305.

Как получить оценку
За семестр можно набрать 100 баллов: лабораторные работы дают 40 баллов, две контрольные работы — 20 баллов, а экзамен — 40 баллов.
За сдачу после срока снимается 2 балла за каждый день.

Сроки
Первая лабораторная работа сдаётся до 29 сентября, вторая — до 20 октября, третья — до 17 ноября, четвёртая — до 8 декабря.
Первая контрольная будет 22 октября, вторая контрольная — 3 декабря.
Экзамен состоится 14 января 2027 года в 9:00, ауд. 214.
4 ноября — праздничный день, занятий нет.
"""

WEEK_HEADINGS = """\
# Introduction to Machine Learning
Spring 2027 | 3 credits | Instructor: Ana Petrova

Classes start on January 25.

### Week 1: Linear regression
- Read chapter 3 of ISLR
- HW1 released

### Week 2: Classification
- HW1 due Friday
- Quiz 1 on Thursday

### Week 3: Resampling
- HW2 released

### Week 4: Regularization
- HW2 due Friday 23:59
- Project proposal due Sunday

### Week 5: Review and midterm
- Midterm exam on Tuesday, 14:00, Room B12

## Assessment
| What | How much |
|---|---|
| Homework | 40 % |
| Quiz | 10 % |
| Midterm | 20 % |
| Project | 30 % |
"""

KZ_TABLES = """\
| Пән атауы / Название дисциплины | История Казахстана |
|---|---|
| Код | HK 1101 |
| Кредиты | 5 |
| Семестр | осенний 2026-2027 |
| Преподаватель | к.и.н., ст. преподаватель Байжанов Нурлан Серикович |
| e-mail | n.baizhanov@univer.example |

Политика выставления оценок

| Вид контроля | 1 рубеж | 2 рубеж | Итого |
|---|---|---|---|
| Посещаемость | 5 | 5 | 10 |
| СРС | 10 | 10 | 20 |
| Рубежный контроль | 15 | 15 | 30 |
| Экзамен | | | 40 |
| Всего | 30 | 30 | 100 |

График СРС

| № | Задание СРС | Неделя выдачи | Неделя сдачи |
|---|---|---|---|
| 1 | Эссе «Номады Великой степи» | 2 неделя | 5 неделя |
| 2 | Конспект источника по теме «Казахское ханство» | 6 неделя | 9 неделя |
| 3 | Презентация «Алаш» | 10 неделя | 13 неделя |

Начало занятий 1 сентября 2026 г.
Рубежный контроль 1 — 7 неделя, рубежный контроль 2 — 15 неделя.
"""

DOTTED_EU = """\
Module Handbook: Databases (INF-204)
Winter semester 2026/27, Prof. Dr. Jens Weber

Lecture dates: Tuesdays, 10:15 - 11:45, Room H.105 (13.10.2026 - 02.02.2027)
Exercises: Thursdays 14:15-15:45, Room E.012

Exercise sheets are handed in on paper before the exercise session.
Sheet 1 - 29.10.
Sheet 2 - 12.11.
Sheet 3 - 26.11.
Sheet 4 - 10.12.
Christmas break: 24.12.2026 - 06.01.2027
Project presentation: 21.01.2027
Written exam (90 minutes): 09.02.2027, 09:00, Audimax. Retake exam: 30.03.2027.

Final grade: 60% written exam, 40% project. You must reach 50% of the points on the exercise sheets to be admitted.
"""

RU_FORMULA = """\
СИЛЛАБУС
Дисциплина: Операционные системы (OS3205), 5 ECTS
Лектор: PhD, асс. профессор Тлеубаев Арман Болатович
Время: Пн 14:00-15:50 (лекция, каб. 407), Ср 14:00-14:50 (практика, каб. 409)
Семестр: весна 2027, 18.01.2027-14.05.2027

Итоговая оценка = РК1*0,3 + РК2*0,3 + Экзамен*0,4

Лаб 1. Процессы и потоки (дедлайн 08.02)
Лаб 2. Планировщик (дедлайн 01.03)
Лаб 3. Синхронизация (дедлайн 05.04)
Лаб 4. Файловая система (дедлайн 26.04)
РК1: 10.03 14:00
РК2: 05.05 14:00
Экзамен: уточняется офисом регистратора
Лабораторные принимаются с опозданием не более 7 дней, штраф 20%.
Книги: Таненбаум Э., Бос Х. Современные операционные системы. 4-е изд. СПб.: Питер, 2021.
"""

SEMINAR = """\
PHIL 310 — Ethics of Technology
Seminar, Spring 2027. Tuesdays 4:00–6:30 pm, Gates Hall 122
Instructor: Dr. Samuel Osei (s.osei@college.example). Student hours: Thursdays 2–4 pm or by appointment.

What you will do
Participation counts for 15% of the grade, a short presentation for 15%, two response papers for 15% each, and a final paper for 40%.

Response paper 1 is due on February 16 and response paper 2 on March 30, both at the start of class.
The final paper (4000 words) is due May 11 at noon; please send me an outline by April 20.
No class on March 16 (spring recess, March 13–21).
Extensions of up to 48 hours are granted automatically once per term.

Readings
Winner, L. (1980). Do Artifacts Have Politics? Daedalus, 109(1), 121–136.
Vallor, S. Technology and the Virtues. Oxford University Press, 2016.
"""

RU_LIST = """\
Линейная алгебра и геометрия
Преподаватели: Смирнов А.В. (лекции), Гусева О.И. (семинары)
Весна 2027

Занятия: лекции Пн 9.00-10.20 ауд. 101; семинары Чт 10.30-11.50 ауд. 212

Формула оценки
• 0,2 — домашние задания
• 0,3 — коллоквиум
• 0,1 — работа на семинарах
• 0,4 — письменный экзамен

Дедлайны
1) ДЗ-1 — 5 февраля
2) ДЗ-2 — 26 февраля
3) ДЗ-3 — 9 апреля
4) Коллоквиум — 19 марта, 10:30
5) Экзамен — 21 июня, 10:00, ауд. 101, 3 часа

Две худшие домашние работы отбрасываются.
"""

LANGUAGE = """\
English for Academic Purposes 2 (EAP 102)
Teacher: Kate Brown   k.brown@lang.example   Room 3.14
Mon, Wed, Fri 08:30-09:50

Assessment
Continuous assessment: 60%
   Writing portfolio 20%
   Listening & reading tests (2) 20%
   Speaking 20%
Final exam: 40%

Calendar
Unit 1-2      18 Jan - 5 Feb
Test 1        12 Feb, 08:30
Unit 3-4      15 Feb - 12 Mar
Portfolio, first draft      19 Mar
Test 2        16 Apr, 08:30
Portfolio, final version    23 Apr
Final exam    6 May 2027, 10:00-12:00
"""

LAB_COURSE = """\
Химический практикум. Весенний семестр 2026-2027
Группы: ХТ-21, ХТ-22
Старт 18 января 2027.

Лабораторные работы
№ | Тема | Выполнение | Сдача отчёта
1 | Титрование | 25.01.2027 | 01.02.2027
2 | Кинетика реакции | 08.02.2027 | 15.02.2027
3 | Электролиз | 22.02.2027 | 01.03.2027
4 | Синтез аспирина | 15.03.2027 | 29.03.2027

Допуск к работе — письменный конспект. Зачёт 28 апреля в 15:00.
Оценка: отчёты 70%, зачёт 30%.
Техника безопасности: без халата и очков к работе не допускаются.
"""

NO_DATES = """\
Course: Creative Coding
Tutor: Leila Karimova
What we do: sketches, generative art, a small exhibition.
Homework 30%, Project 50%, Participation 20%
"""

ISO_LIST = """\
# Web Development Bootcamp module 3
Dates: 2027-02-01 to 2027-03-26

* 2027-02-12 Assignment: landing page (20 points)
* 2027-02-26 Assignment: REST API (30 points)
* 2027-03-12 Quiz (10 points, 45 min)
* 2027-03-26 Final project demo (40 points)
"""

BROKEN_PDF_TEXT = """\
MATH 251                                   Spring 2027
CALCULUS III                               Dr. R. Singh
Office: Lunt 305, Hours: W 3-5pm           rsingh@univ.example

Homework (weekly)      20%
Quizzes                10%
Exam 1   (Feb 11)      20%
Exam 2   (Mar 18)      20%
Final    (Apr 29, 9 am) 30%

The two lowest homework scores and the lowest quiz score will be dropped.
"""

ALL = {k: v for k, v in globals().items() if k.isupper() and isinstance(v, str)}
