"""Syllabi in styles that differ from the sample documents. They keep the parsers from learning the samples by heart."""

from __future__ import annotations

import datetime as dt
import io
import re

from docx import Document

from orbit.modules.imports.document import Extracted
from orbit.modules.imports.syllabus import parse_syllabus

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

US_TABLE = """\
# HIST 210: The Silk Roads
Professor Helen Wu | hwu@liberal.example | Office Hours T/Th 1-2 | Spring 2027
Meets T/Th 11:00-12:15, Morse Hall 204

### Requirements
Map quiz (5%), Two short papers (20% each), Midterm (20%), Final exam (25%), Discussion section (10%)
Late papers drop one third of a letter grade per day.

### Class Schedule (subject to change)
| Date | Topic | Reading | Due |
|---|---|---|---|
| T 1/19 | Introduction | none | |
| Th 1/21 | Geography of Eurasia | Frankopan, ch. 1 | |
| T 1/26 | Sogdian merchants | Frankopan, ch. 2 | Map quiz |
| Th 1/28 | Religions on the move | Hansen, 25-55 | |
| T 2/9 | Tang cosmopolitanism | Hansen, 140-167 | Paper 1 due |
| T 3/2 | Mongol peace | Weatherford, ch. 8 | |
| Th 3/4 | MIDTERM (in class) | | |
| T 3/9 & Th 3/11 | NO CLASS - Spring Break | | |
| Th 4/15 | Rediscovery | Hopkirk, ch. 1 | Paper 2 due |
| T 5/4 | Final exam 8:00-10:00 am | | |
"""

UK_STYLE = """\
Module: Introduction to Computer Networks
Module code: COMP2042    Credits: 20    Semester 2, 2026-27
Module convenor: Dr Priya Nair (priya.nair@uk.example)

Teaching: two one-hour lectures (Tuesday 11:00-12:00 LT3; Friday 09:00-10:00 LT3) and a two-hour lab (Wednesday 14:00-16:00, Lab A32) every week.
Teaching starts on Monday 25 January 2027. The Easter break is from 22 March to 11 April.

Assessment
Coursework 1 (20%): socket programming. Deadline: 4pm Thursday 18 February 2027 (Week 4). Expected effort: about 15 hours.
Coursework 2 (30%): protocol design, group of three. Deadline: 4pm Thursday 22 April 2027.
Examination (50%): two hours, May/June examination period, date to be announced by the Examinations Office.

Work submitted late is subject to a penalty of 5% per working day. Extenuating circumstances forms must reach the office within 7 days.

Reading list
Kurose, J. and Ross, K. (2021) Computer Networking: A Top-Down Approach. 8th edn. Pearson.
"""

RU_WEEKLY = """\
Курс «Алгоритмы и структуры данных», ФПМИ, весна 2027
Лектор Дмитрий Волков, dvolkov@fpmi.example, телеграм @volkov_algo
Лекции по субботам 10:00–11:30 онлайн, семинары по средам 18:30–20:00, ауд. 517.

Правила
Каждую неделю выдаётся домашнее задание. Дедлайн — воскресенье, 23:59 той же недели, если не указано иное.
Опоздание меньше суток — минус 30 %, дальше задание не принимается.

Оценка = 0.4 × ДЗ + 0.2 × КР + 0.4 × Экзамен

План
Неделя 1 (8–14 февраля). Сложность, рекурсия. ДЗ 1
Неделя 2 (15–21 февраля). Сортировки. ДЗ 2
Неделя 3 (22–28 февраля). Кучи и очередь с приоритетом. ДЗ 3
Неделя 4 (1–7 марта). Хеш-таблицы. ДЗ 4, контрольная работа на семинаре
Неделя 5 (8–14 марта). Деревья поиска. ДЗ 5
Неделя 6 (15–21 марта). Графы: обходы. ДЗ 6
Экзамен 27 марта в 11:00, онлайн, 2 часа.
"""

MIXED_POINTS = """\
ECON 201 Principles of Microeconomics
Instructor Marat Suleimenov, marat.s@econ.example. Classroom 2.105. Sections meet Mon and Thu, 13:00-14:15.
Semester runs 18 January to 30 April 2027.

Your grade (1000 points)
Problem sets 5 x 40 = 200 points
Two midterms 200 points each
Team case 100 points
Final 300 points

Problem set 1: 1 Feb. Problem set 2: 15 Feb. Problem set 3: 8 Mar. Problem set 4: 5 Apr. Problem set 5: 19 Apr. All problem sets are due at 13:00, before class.
Midterm 1 will be given on Thursday, February 25, in class. Midterm 2 is on Thursday, April 8, in class.
Team case presentations take place on April 26 and 29.
The final exam is scheduled for May 10, 09:00-11:00 in the Sports Hall.
Missing a midterm without a doctor's note means zero points. Regrade requests are accepted until May 14.
"""

BILINGUAL = """\
СИЛЛАБУС / SYLLABUS
Курс / Course: Базы данных (Databases), CSE-2207
Преподаватель / Instructor: Aliya Bekova, PhD, a.bekova@aitu.example
Кредиты / Credits: 5
Аудитория / Room: C1.3.320, Пт 08:00-10:50
Период / Period: 11.01.2027 - 19.03.2027

Оценивание / Grading:
Регистрационный контроль (Attestation) 1 - 30%
Регистрационный контроль (Attestation) 2 - 30%
Финальный экзамен (Final exam) - 40%

Задания / Assignments:
Assignment 1. ER-модель. Неделя 3
Assignment 2. SQL DDL/DML. Неделя 5
Assignment 3. Сложные запросы. Неделя 8
Final project (защита): 19.03.2027, 08:00
"""

KAZNU = """\
КАЗАХСКИЙ НАЦИОНАЛЬНЫЙ УНИВЕРСИТЕТ
СИЛЛАБУС
Весенний семестр 2026-2027 уч. год

| ID и наименование дисциплины | Самостоятельная работа студента (СРС) | Кол-во кредитов | Общее кол-во кредитов |
| BDA2203 Базы данных | 5 | Лекции (Л) 2, Лаб. занятия 1 | 5 |
| Лектор | Сериков Нурлан Асетович, PhD | E-mail: serikov@univer.example | Телефон: 8 727 000 00 00 |
| Время и место лекций | Среда, 11:00–12:50, ауд. 304 | Лабораторные | Пятница, 9:00–9:50, ауд. 118 |

Политика оценивания: РК 1 — 100 баллов, РК 2 — 100 баллов, экзамен — 100 баллов.
Итоговая оценка = (РК1 + РК2)/2 · 0,6 + Экзамен · 0,4

## Календарь (график) реализации содержания дисциплины

| Неделя | Название темы | Кол-во часов | Макс. балл |
| Модуль 1. Реляционная модель | | | |
| 1 | Л1. Введение в базы данных | 2 | |
| 1 | ЛЗ 1. Установка PostgreSQL | 1 | 8 |
| 2 | Л2. Реляционная алгебра | 2 | |
| 3 | СРСП 1. Консультация по выполнению СРС 1 | | |
| 4 | СРС 1. Проектирование схемы (сдача до 14.02.2027) | | 20 |
| 7 | РК 1 | | 100 |
| 10 | СРС 2. Оптимизация запросов | | 25 |
| 15 | РК 2 | | 100 |
| | Итоговый контроль (экзамен) | | 100 |
"""

KAZNU_FULL = """\
КАЗАХСКИЙ НАЦИОНАЛЬНЫЙ УНИВЕРСИТЕТ ИМЕНИ АЛЬ-ФАРАБИ
Факультет информационных технологий
СИЛЛАБУС
Осенний семестр 2026-2027 уч. год
Образовательная программа «6B06102 – Информационные системы»

| ID и наименование дисциплины | Самостоятельная работа обучающегося (СРО) | Лекции (Л) | Практ. занятия (ПЗ) | Лаб. занятия (ЛЗ) | Общее кол-во кредитов | Самостоятельная работа обучающегося под руководством преподавателя (СРОП) |
| 98765 Алгоритмы и структуры данных | 4 | 1.7 | 0 | 3.3 | 5 | 6 |
| АКАДЕМИЧЕСКАЯ ИНФОРМАЦИЯ О ДИСЦИПЛИНЕ | АКАДЕМИЧЕСКАЯ ИНФОРМАЦИЯ О ДИСЦИПЛИНЕ | | | | | |
| Формат обучения | Цикл, компонент | Типы лекций | Типы практических занятий | Форма и платформа итогового контроля | | |
| Офлайн | БД, ВК | Проблемная лекция | Лабораторные работы | Письменный экзамен, Univer | | |
| Лектор (ы) | Ахметов Болат Серикович, к.т.н., доцент | | | | | |
| e-mail: | akhmetov.b@univer.example | | | | | |
| Ассистент (ы) | Садыкова Айгуль Маратовна, s.aigul@univer.example | | | | | |

## МЕТОДЫ ОЦЕНИВАНИЯ

| Формативное и суммативное оценивание | Баллы % содержание |
| Активность на лекциях | 5 |
| Выполнение лабораторных заданий | 20 |
| Самостоятельная работа | 25 |
| Проектная и творческая деятельность | 10 |
| Итоговый контроль (экзамен) | 40 |
| ИТОГО | 100 |

Календарь (график) реализации содержания дисциплины. Методы преподавания и обучения.

| Неделя | Название темы | Кол-во часов | Макс. балл |
| МОДУЛЬ 1 Линейные структуры | | | |
| 1 | Л 1. Введение в анализ алгоритмов | 1 | |
| | ЛЗ 1. Оценка сложности | 2 | 5 |
| 2 | Л 2. Списки и стеки | 1 | |
| | ЛЗ 2. Реализация стека | 2 | 5 |
| | СРОП 1. Консультации по выполнению СРО 1 | | |
| 3 | Л 3. Очереди и деки | 1 | |
| | СРО 1. Сравнение реализаций очереди | | 20 |
| 7 | Л 7. Хеш-таблицы | 1 | |
| | Рубежный контроль 1 | | 100 |
| 8 | Л 8. Деревья поиска | 1 | |
| 12 | СРО 2. Проект «Телефонный справочник» | | 25 |
| 15 | Л 15. Обзор курса | 1 | |
| | Рубежный контроль 2 | | 100 |
| Итоговый контроль (экзамен) | | | 100 |
| ИТОГО за дисциплину | | | 100 |
"""

SATBAYEV = """\
SATBAYEV UNIVERSITY
Институт автоматики и информационных технологий
СИЛЛАБУС
CSE1234 «Операционные системы»
5 кредитов (2/1/0/2)
Семестр: весенний, 2026-2027 учебный год
Лектор: Ибраева Динара Маратовна, d.ibraeva@univer.example, ауд. 712 ГУК
Лекции: вторник 10:05–11:55, ауд. 253 ГМК; Практика: четверг 14:15–15:05, ауд. 712 ГУК

## Календарно-тематический план

| Неделя | Тема лекции | Тема практических работ | Ссылка на литературу | Задание | Срок сдачи |
| 1 | Введение. История ОС | Установка Linux | [1], гл. 1 | | |
| 2 | Процессы и потоки | Команды оболочки | [1], гл. 2 | Задание 1 | 3 неделя |
| 3 | Планирование процессов | Сигналы | [1], гл. 3 | Задание 2 | 5 неделя |
| 8 | Первая промежуточная аттестация | | | | |
| 9 | Виртуальная память | Подкачка | [2], гл. 9 | Задание 3 | 11 неделя |
| 15 | Вторая промежуточная аттестация | | | | |

## График сдачи требуемых работ

| № п/п | Виды контроля | Макс. балл недели | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | Итого макс. баллов |
| 1 | Активность на лекционных обсуждениях | 1 | * | * | * | * | * | | | | * | * | * | * | * | | | 10 |
| 2 | Выполнение заданий (СРСП) | 3 | | * | | * | | * | | | * | | * | | | | | 15 |
| 3 | Самостоятельная работа студентов (СРС) | 5 | | | * | | | | * | | | | | * | | | | 15 |
| 4 | 1-я промежуточная аттестация (Midterm) | 10 | | | | | | | | * | | | | | | | | 10 |
| 5 | 2-я промежуточная аттестация (Endterm) | 10 | | | | | | | | | | | | | | | * | 10 |
| 6 | Итоговый экзамен | 40 | | | | | | | | | | | | | | | | 40 |
| | Всего в сумме | | | | | | | | | | | | | | | | | 100 |
"""

KBTU = """\
KAZAKH-BRITISH TECHNICAL UNIVERSITY
School of Information Technology and Engineering
SYLLABUS
Discipline: INFT2205 Web Development
Number of credits: 5 ECTS (2/0/1)
Term: Spring 2027

| Personal Information about the Instructor | Time and place of classes | Time and place of classes | Time and place of classes | Contact information |
| Personal Information about the Instructor | Lessons | Office Hours | Room | e-mail |
| Bekzat Nurlanov, MSc, senior lecturer | Mon 10:00-11:50, Wed 10:00-10:50 | Tue 14:00-15:00 | 461 | b.nurlanov@univer.example |

Course duration: 15 weeks, 18 January – 30 April 2027

## Course assessment parameters

| Type of activity | Final scores |
| Attendance/participation | 10% |
| Laboratory works | 20% |
| Midterm exam | 15% |
| Endterm exam | 15% |
| Final exam | 40% |
| Total | 100% |

## Tasks for students' independent study (SIS)

| № | Topics for independent study | Hours | Literature | Form of control | Deadline, week |
| 1 | HTML forms | 4 | [1] | SIS 1 | 4 |
| 2 | REST client | 6 | [2] | SIS 2 | 7 |
| 3 | Authorization | 6 | [2] | SIS 3 | 12 |

## Course calendar

| Week | Class work topic | Lectures (hours) | Labs (hours) | SIS (hours) |
| 1 | HTML and CSS | 2 | 1 | 3 |
| 2 | JavaScript basics | 2 | 1 | 3 |
| 8 | Midterm exam | 2 | 1 | 3 |
| 9 | Node.js | 2 | 1 | 3 |
| 14 | Deployment | 2 | 1 | 3 |
| 15 | Endterm exam | 2 | 1 | 3 |
"""

ENU_KAZAKH = """\
Л.Н. Гумилев атындағы Еуразия ұлттық университеті
Ақпараттық технологиялар факультеті
СИЛЛАБУС
Пәннің атауы: Операциялық жүйелер
Пәннің коды: OZh 2207
Кредит саны: 5
2026-2027 оқу жылы, көктемгі семестр
Оқытушы: Жұмабаева Әсел Қанатқызы, assel@univer.example
Дәріс: сейсенбі 10:00–11:50, 301 ауд.; Зертханалық сабақ: бейсенбі 12:00–13:50, 214 ауд.

## Бағалау саясаты

| Бақылау түрі | Үлесі, % |
| Аралық бақылау 1 | 30 |
| Аралық бақылау 2 | 30 |
| Емтихан | 40 |
| Барлығы | 100 |

## Пәннің күнтізбелік жоспары

| Апта | Дәріс тақырыбы | Тапсырма | Тапсыру мерзімі | Балл |
| 1 | Операциялық жүйелерге кіріспе | | | |
| 2 | Процестер мен ағындар | СӨЖ 1. Процестерді талдау | 5 ақпан 2027 ж. | 20 |
| 3 | Жоспарлау алгоритмдері | | | |
| 7 | Жадты басқару | Аралық бақылау 1 | 2 наурыз | 100 |
| 10 | Файлдық жүйелер | СӨЖ 2. Файлдық жүйелерді салыстыру | 26 наурыз, 18:00 | 20 |
| 15 | Қауіпсіздік | Аралық бақылау 2 | 27 сәуір | 100 |

Емтихан: 12 мамыр 2027 ж., сағат 10:00, 301 ауд.
"""

UK_HANDBOOK = """\
School of Computer Science
Module Handbook 2026/27
COMP2043 Operating Systems and Concurrency
Module convenor: Dr Helen Carter (h.carter@uni.example)
Credits: 20 (10 ECTS)
Semester: Spring 2027
Teaching starts on Monday 25 January 2027. Easter vacation: 22 March – 9 April 2027.
Lectures: Monday 11:00–12:00 (LT1) and Thursday 14:00–15:00 (LT3). Labs: Friday 10:00–12:00, A32.

## Assessment

| Assessment | Weighting | Format | Submission | Feedback due |
| Coursework 1: Scheduler | 20% | 2,000 words | Week 5, Thursday 15:00 | Week 8 |
| In-class test | 15% | 50 minutes | Week 7 | Week 9 |
| Coursework 2: Concurrency | 25% | Code and report | Week 10, Thursday 15:00 | 15 working days |
| Exam | 40% | 2 hours | May/June examination period | n/a |

Work submitted up to 5 working days late will be penalised by 10%. The pass mark is 40%.
"""

US_LATE_POLICY = """\
HIST 214: The Modern Middle East
Spring 2027 · Mon/Wed 10:30–11:45 a.m., Wheeler 102
Professor Daniel Reyes · dreyes@college.example · Office hours: Tuesdays 2–4 p.m., Dwinelle 3210

The semester runs from January 20 through May 7. The last day to add a class is January 29; the last day to drop without a W is February 12. Spring recess is March 22–26.

## Assignments and grading

There are two papers, a midterm and a final. Each paper counts for 25 percent of your grade, the midterm for 20 percent and the final for 30 percent.
The first paper (5–6 pages) is due in class on Wednesday, February 17. The second paper (8–10 pages) is due by 5:00 p.m. on Friday, April 23.
The midterm will be held in class on March 10. The final exam is set by the registrar for Thursday, May 13, 8:00–11:00 a.m.

## Late work

Papers lose one third of a letter grade per day. For example, a paper due on Monday, February 8 that arrives on February 10 drops from A- to B. I do not accept papers after May 7. Extensions must be requested at least 48 hours in advance.
If you will miss class for a religious holiday, please tell me by February 3.
Students registered with the accessibility office should send me their letter before January 29.
Grades for the first paper will be returned by March 3.
"""

US_LINES = """\
CS 341: Distributed Systems, Spring 2027
Prof. Jane Doe | jdoe@college.example | OH: Mon 2-3pm, Gates 412
Lectures TTh 1:30-2:50 PM, Hewlett 200

Grading: 4 programming assignments (15% each), paper summaries 10%, midterm 10%, final project 20%.
You have 3 late days in total. Regrade requests within 7 days.

Schedule (subject to change)
Tue 1/19  Introduction, RPC. HW1 out
Thu 1/21  Time and clocks. Read: Lamport 1978
Tue 1/26  Consistency. Project teams formed
Thu 1/28  Primary-backup. HW1 due 11:59pm, HW2 out
Tue 2/2   Paxos. Read: Paxos Made Simple
Thu 2/11  Raft. HW2 due 11:59pm
Tue 2/16  No class (Presidents' week)
Thu 2/18  Midterm (in class)
Thu 3/4   HW3 due
Tue 3/16  Project proposal due by 5pm
Thu 4/15  HW4 due 11:59pm
Tue 5/4   Project presentations
Fri 5/7   Final report due
"""

BOOTCAMP = """\
# Буткемп «Frontend с нуля»
**Даты:** 1 февраля – 26 марта 2027
**Занятия:** пн, ср, пт 19:00–21:00, Zoom
**Куратор:** Алина Ким, alina@bootcamp.example

## Неделя 1. HTML и CSS (1–7 февраля)
- Структура страницы, семантика
- Флексбоксы
- **Домашка 1:** сверстать лендинг. Дедлайн — воскресенье, 23:59

## Неделя 2. JavaScript (8–14 февраля)
- Функции и массивы
- **Домашка 2:** калькулятор, сдать до 14.02

## Неделя 4. Проект (22–28 февраля)
- Чекпоинт проекта: четверг 25 февраля, 18:00

## Неделя 8. Финал (22–26 марта)
- Защита проектов (Demo Day): пятница, 26 марта, 18:00

Оплата обучения до 25 января. Новый поток стартует 5 апреля.
"""

LAB_GROUPS = """\
Физика. Механика
График лабораторных работ, весенний семестр 2027 года
Начало семестра 25 января 2027 г.

| № | Лабораторная работа | 1 подгруппа | 2 подгруппа | Сдача отчёта |
| 1 | Маятник | 02.02 | 09.02 | 16.02 |
| 2 | Упругий удар | 16.02 | 23.02 | 02.03 |
| 3 | Вязкость жидкости | 02.03 | 09.03 | 16.03 |
"""

LAB_GROUPS_ONLY = """\
Электротехника: график выполнения лабораторных работ, весна 2027

| Лабораторная работа | Подгруппа А | Подгруппа Б |
| ЛР 1. Закон Ома | 03.02, 10:40 | 10.02, 10:40 |
| ЛР 2. RC-цепи | 17.02, 10:40 | 24.02, 10:40 |
| ЛР 3. Трансформатор | 03.03, 10:40 | 10.03, 10:40 |
"""

EMAIL = """\
From: Dr. Sarah Klein <s.klein@college.example>
Sent: Monday, January 18, 2027 9:12 AM
To: BUS 310 students
Subject: BUS 310 Marketing Strategy: dates for the next weeks

Dear all,

a few reminders for the coming weeks:

- Case memo 1 is due this Friday, January 22, by 5 pm on Canvas.
- Quiz 2 has been moved from January 27 to February 3.
- The group project outline is due February 12 (one page, PDF).
- No class on February 15.
- Guest lecture by Anna Berg on February 17, attendance is mandatory.

The midterm will be on Monday, March 1, 2:00–3:15 pm in Hall 4.
I graded the diagnostic test of January 13, results are online.

Best,
Sarah Klein
"""

TWO_LANGUAGES = """\
| Пән атауы / Название дисциплины | Деректер қоры / Базы данных |
| Пән коды / Код дисциплины | DB 2301 |
| Кредит саны / Количество кредитов | 6 |
| Оқытушы / Преподаватель | Нұрланова Айгерім Серікқызы |
| Семестр | көктемгі / весенний 2027 |

Қорытынды баға / Итоговая оценка: АБ1 (РК1) 30%, АБ2 (РК2) 30%, емтихан (экзамен) 40%

| Апта / Неделя | Тақырып / Тема | Тапсырма / Задание | Мерзімі / Срок |
| 1 | Кіріспе / Введение | | |
| 2 | ER-модель | СӨЖ 1 / СРС 1: ER-диаграмма | 05.02.2027 |
| 4 | SQL | Зертханалық жұмыс 1 / Лабораторная работа 1 | 19.02.2027 |
| 8 | Нормалау / Нормализация | Аралық бақылау 1 / Рубежный контроль 1 | 09.03.2027 |
| 15 | Қорытынды / Итоги | СӨЖ 2 / СРС 2: жоба / проект | 30.04.2027 |
"""

AITU = """\
Astana IT University
Syllabus. Advanced Programming 1, SE-2301
Trimester 2, 2026-2027 academic year. The trimester lasts from 30 November 2026 to 12 February 2027.
Total = 0.3*1stAtt + 0.3*2ndAtt + 0.4*Final

| Week | Topic | Practice | Deadlines |
| 1 | Go basics | Environment setup | |
| 3 | Interfaces | HTTP server | Assignment 1 released |
| 5 | Databases | Migrations | Assignment 1 due, 1st attestation |
| 8 | Concurrency | Worker pool | Assignment 2 due by Sunday 23:59 |
| 10 | Summary | Defense | 2nd attestation, Assignment 3 |
"""

HSE = """\
Программа учебной дисциплины «Теория вероятностей»
Первый модуль 2026/2027 учебного года, 1 сентября – 31 октября 2026 г.
Лектор: Соколов Андрей Викторович

Оитог = 0,2·Одз + 0,3·Окр + 0,5·Оэкз, где Одз — средняя оценка за домашние задания, Окр — оценка за контрольную работу.
Оценки округляются до целых. Пересдача проводится до 15 января.

Сроки сдачи домашних заданий: ДЗ-1 — 20 сентября, ДЗ-2 — 4 октября, ДЗ-3 — 18 октября.
Контрольная работа пройдёт 10 октября на лекции, экзамен — 27 октября, 10:00.
"""

MATRIX_MARKS = """\
MATH 162 Calculus II, Fall 2026
Classes begin Monday, August 24, 2026 and end Friday, December 4, 2026.

| Assessment | Weight | W3 | W6 | W9 | W12 | W15 |
| Quiz | 20% | x | x | | x | x |
| Midterm exam | 30% | | | x | | |
| Final exam | 50% | | | | | x |
"""

CANVAS = """\
Assignments - CS 210 Algorithms

Upcoming Assignments

Problem Set 1
Due Jan 29 at 11:59pm | 20 pts

Quiz 1
Available until Feb 5 at 11:59pm | Due Feb 4 at 11:59pm | -/15 pts

Problem Set 2
Not available until Feb 8 at 12am | Due Feb 19 at 11:59pm | 20 pts

Midterm Exam
Mar 3 at 10am | 100 pts
"""

MOODLE = """\
Курс: Компьютерные сети
Преподаватель: Омарова Гульнара Сериковна

Лабораторная работа 1. Настройка маршрутизатора
Открыто с: понедельник, 18 января 2027, 00:00
Срок сдачи: пятница, 29 января 2027, 23:59

Лабораторная работа 2. VLAN
Открыто с: понедельник, 1 февраля 2027, 00:00
Срок сдачи: пятница, 12 февраля 2027, 23:59

Тест по модулю 1
Тест открывается: среда, 17 февраля 2027, 09:00
Тест закрывается: среда, 17 февраля 2027, 21:00
"""

MESSENGER = """\
Всем привет! Дедлайны по матану на ближайший месяц 👇
🔴 ИДЗ 1 — 25.01
🔴 ИДЗ 2 — 08.02 (вариант по списку)
🔴 кр по пределам — 15 февраля на паре
Коллоквиум переносится с 3 на 10 марта, ауд. 412
Кто не сдал ИДЗ за осень — пересдача 20.01
Лекции 22 марта не будет, Наурыз
"""

KAZNMU = """\
КАЗАХСКИЙ НАЦИОНАЛЬНЫЙ МЕДИЦИНСКИЙ УНИВЕРСИТЕТ
Силлабус дисциплины «Анатомия человека»
Код дисциплины: Ana 1202
Объём: 5 кредитов (150 часов)
Курс 1, семестр 2, 2026/2027 учебный год
Преподаватель: к.м.н. Ахметова Сауле Кайратовна, тел. 8 (727) 338-70-90

| № | Дата | Тема занятия | Форма проведения | Часы |
| 1 | 19.01.2027 | Введение в анатомию | Практическое занятие | 2 |
| 2 | 26.01.2027 | Осевой скелет | Практическое занятие | 2 |
| 3 | 02.02.2027 | Череп | Работа в малых группах | 2 |
| 4 | 09.02.2027 | Рубежный контроль №1 | Тестирование | 2 |
| 5 | 16.02.2027 | Мышцы туловища | Практическое занятие | 2 |
| 6 | 23.03.2027 | Рубежный контроль №2 | Устный опрос | 2 |

Итоговая оценка: ОРД 60% + экзамен 40%
Экзамен проводится в два этапа: тестирование 17 мая 2027 г. в 9:00 и ОСПЭ 21 мая 2027 г.
"""

AUSTRALIAN = """\
COMP1511 Programming Fundamentals, Term 1 2027 (15 February - 23 April)
| Assessment | Details |
|---|---|
| Assignment 1 | Worth 20%. Due 6pm Friday 12 March. Submitted via the course website. |
| Assignment 2 | Worth 25%. Due 6pm Friday 16 April. Late penalty 5% per day. |
| Weekly labs | Worth 10%. Submit by Sunday 11:59pm each week. |
| Final exam | Worth 45%. During the exam period, 30 April - 13 May. |
"""

UK_PROSE = """\
BUSM3001 Corporate Finance
Module leader: Dr Priya Nair (p.nair@uni.example)
Teaching runs from the week commencing 25 January 2027 for ten weeks.

Assessment 1: Individual report (2,000 words), 40%. Due: Monday 1 March 2027, 12 noon.
Assessment 2: Group presentation, 20%. Presentations take place in the week commencing 22 March 2027.
Assessment 3: Final examination (2 hours), 40%. Held between 10 and 21 May 2027; the date is published by the Exams Office in March.
Marks for Assessment 1 will be released by 22 March 2027. The resit period is 9-20 August 2027.
"""

RU_NOTICE = """\
Философия науки, весна 2027, доцент Ли А. В.
Занятия начинаются 27 января. На 5-й неделе пишем контрольную работу, на 10-й — коллоквиум по Куну и Попперу.
Реферат (10–12 страниц) нужно прислать не позднее 9 апреля, тему согласовать до 26 февраля.
Защита рефератов пройдёт 23 и 30 апреля. Зачёт — 14 мая в 12:00, ауд. 305.
Оценка: контрольная 20%, коллоквиум 20%, реферат с защитой 40%, зачёт 20%.
"""

US_CALENDAR = """\
MATH 240 Linear Algebra, Spring 2027
MWF 11:00-11:50, Room 204
| Week | Monday | Wednesday | Friday |
|---|---|---|---|
| 1 (Jan 18) | No class (MLK) | Systems of equations | Row reduction |
| 2 (Jan 25) | Vectors | Matrix algebra | Inverses; HW 1 due |
| 3 (Feb 1) | Determinants | Quiz 1 | Subspaces; HW 2 due |
| 4 (Feb 8) | Bases | Review | Exam 1 |
"""

WORKS_ACROSS = """\
Химия. График сдачи лабораторных работ, весна 2027
| Подгруппа | ЛР 1 | ЛР 2 | ЛР 3 |
|---|---|---|---|
| 1 | 02.02 | 16.02 | 02.03 |
| 2 | 09.02 | 23.02 | 09.03 |
"""

KAZAKH_PROSE = """\
Пән: Қазақстан тарихы, HK 1101
Оқытушы: Сәрсенов Болат Ерланұлы
2027 жылғы көктемгі семестр. Сабақтар 18 қаңтарда басталады.
СӨЖ тапсыру мерзімдері: СӨЖ 1 – 12 ақпан, СӨЖ 2 – 26 наурыз, СӨЖ 3 – 23 сәуір.
Аралық бақылау 1 – 8 апта, аралық бақылау 2 – 15 апта.
Емтихан 14 мамырда сағат 10:00-де, 301 ауд.
Бағалау: СӨЖ 30%, аралық бақылау 30%, емтихан 40%.
"""

WEEK_CELLS = """\
Кафедра истории Казахстана
СИЛЛАБУС
HIK1201 История Казахстана, 5 кредитов
Осенний семестр 2026-2027 учебного года
Лекторы: Касымов Ерлан Болатович

Итоговая оценка по дисциплине = (РК1 + РК2) / 2 * 0,6 + ИК * 0,4

Тематический план

| Недели | Содержание занятий | Часы | Баллы |
|---|---|---|---|
| 1 | Л1. Введение в курс<br>ПЗ1. Источники и историография<br>СРСП1. Консультация по СРС1 | 3 | 10 |
| 2 | Л2. Древний Казахстан<br>ПЗ2. Саки и усуни | 3 | 10 |
| 4 | Л4. Тюркские каганаты<br>ПЗ4. Рунические памятники<br>СРС1. Эссе «Кочевая цивилизация» | 3 | 20 |
| 7 | Л7. Золотая Орда<br>ПЗ7. Контрольная работа 1<br>РК1 | 3 | 100 |
| 13 | Л13. Казахстан в XX веке<br>СРСП5. Приём СРС2 | 3 | 20 |
| 15 | Л15. Независимый Казахстан<br>РК2 | 3 | 100 |
"""

TWO_LINE_HEADER = """\
Силлабус дисциплины «Экология»
Осенний семестр 2026-2027 учебного года

| № | Вид работы | Сроки | | Баллы |
| | | Выдача | Сдача | |
| 1 | Реферат | 07.09.2026 | 02.10.2026 | 20 |
| 2 | Презентация | 05.10.2026 | 06.11.2026 | 20 |
| 3 | Экзамен | | 21.12.2026, 10:00 | 40 |
"""

NOT_DEADLINES_RU = """\
Силлабус: История, IST 1101
Весенний семестр 2027. Начало занятий 18 января 2027.

Политика курса
Протокол №5 от 12.01.2027. Утверждено 20.01.2027.
Например, эссе, сданное 10 февраля вместо 8 февраля, теряет 10%.
Последний день регистрации на дисциплину — 29 января. Оплата обучения до 1 февраля.
Работы, присланные после 14 мая, не принимаются. Апелляция — до 25 мая.
Оценки за реферат будут выставлены до 20 марта.
Экскурсия в музей 3 марта. Встреча со студентами 5 марта в 12:00.
Расписание экзаменов появится 10 апреля на сайте.
Консультация перед экзаменом 12 мая в 10:00.
Списки групп на лабораторные работы вывешены 19 января.
"""

NOT_DEADLINES_EN = """\
HIST 200 World History, Spring 2027
Classes begin January 19, 2027.

Policies
Assignments submitted after May 7 will not be graded. An essay due February 8 and submitted February 10 loses two points.
The exam schedule will be published on April 2. Grades for Essay 1 are posted by March 5.
Register for the library tour by February 1. Drop deadline: February 12.
Make-up exam requests must reach me by March 1. The syllabus was updated on January 10.
Students who miss the midterm for a documented reason may take it on March 20.
"""

KAZAKH_TIMETABLE = """\
Кесте / Расписание, көктемгі семестр 2027
| Апта күні | Уақыты | Пән | Сабақ түрі | Аудитория | Оқытушы | Апта |
|---|---|---|---|---|---|---|
| Дүйсенбі | 09:00-09:50 | Операциялық жүйелер | дәріс | 301 | Жұмабаева Ә.Қ. | |
| Дүйсенбі | 10:00-11:50 | Операциялық жүйелер | зертханалық | 214 | Жұмабаева Ә.Қ. | тақ |
| Сәрсенбі | 12:00-13:50 | Физика | практика | 118 | Серіков Б.А. | жұп |
| Жұма | 09:00-10:50 | Ағылшын тілі | практика | 405 | Smith J. | |
"""

LISTED_WEEKS = """\
Дисциплина: Операционные системы (CSCI2106), 5 ECTS
Семестр: весна 2027 (18.01.2027 – 30.04.2027)
Лекции: вторник 13:00-14:50, ауд. 446. Практика: четверг 09:00-10:50, ауд. 271

## Система оценивания

| Вид контроля | Кол-во | Баллы | Неделя |
| Аттестация 1 | 1 | 30 | 8 |
| Аттестация 2 | 1 | 30 | 15 |
| в т.ч. лабораторные работы | 3 | по 10 | 2, 6, 13 |
| Финальный экзамен | 1 | 40 | 16-17 |
| Итого | | 100 | |

## График СРС

| № | Задание | Выдача | Сдача | Баллы |
| 1 | Планировщик процессов: отчёт | 26.01 | 09.02 | 5 |
| 2 | Файловая система FUSE | 16.03 | 13.04 до 23:59 | 10 |
"""

ALL = {k: v for k, v in globals().items() if k.isupper() and isinstance(v, str)}


def summary(doc: Extracted) -> dict[str, object]:
    """The parts of a draft that matter, one line each. `?` marks what the parser is not sure about, `-` a missing date."""
    draft = parse_syllabus(doc, today=dt.date(2027, 1, 18))
    names = {c.key: c.name for c in draft.components}
    items = []
    for i in draft.items:
        if i.kind == "reading":
            continue
        when = f"{i.due_date or '-'}{f' {i.due_time:%H:%M}' if i.due_time else ''}{'?' if i.confidence < 0.7 else ''}"
        score = f" [{i.max_score:g}]" if i.max_score else ""
        items.append(f"{when} {i.kind}: {i.title}{score} → {names.get(i.component_key, '-')}")
    return {
        "course": f"{draft.course.title} | {draft.course.code} | {draft.course.instructor} | {f"{draft.course.credits:g}" if draft.course.credits else "-"}",
        "term": f"{draft.term.start} {draft.term.end}",
        "weights": [f"{c.name} {c.weight:g}" for c in draft.components],
        "classes": [f"{c.kind} {''.join(map(str, c.weekdays))} {c.start:%H:%M}-{c.end:%H:%M} {c.location}".strip() for c in draft.classes],
        "items": items,
        "outline": [f"{t.week or '-'} {t.title}" for t in draft.outline],
        "warnings": [w.code for w in draft.warnings],
    }


# What a careful person would write down after reading the document.
EXPECTED: dict[str, dict[str, object]] = {
    "LISTED_WEEKS": {
        "course": "Операционные системы | CSCI 2106 |  | 5",
        "term": "2027-01-18 2027-04-30",
        "weights": ["Аттестация 1 30", "Аттестация 2 30", "Финальный экзамен 40"],
        "items": [
            "2027-01-29? lab: Лабораторная работа 1 [10] → -", "2027-02-09 assignment: СРС 1: Планировщик процессов: отчёт [5] → -",
            "2027-02-26? lab: Лабораторная работа 2 [10] → -", "2027-04-13 23:59 assignment: СРС 2: Файловая система FUSE [10] → -",
            "2027-04-16? lab: Лабораторная работа 3 [10] → -", "2027-05-11? exam: Финальный экзамен [40] → Финальный экзамен",
        ],
    },
    "KAZNU": {
        "course": "Базы данных | BDA 2203 | Сериков Нурлан Асетович | 5",
        "weights": ["РК 1 30", "РК 2 30", "Экзамен 40"],
        "classes": ["lecture 3 11:00-12:50 ауд. 304", "lab 5 09:00-09:50 ауд. 118"],
        "items": [
            "2027-02-14 assignment: СРС 1. Проектирование схемы [20] → -", "2027-03-03? exam: РК 1 [100] → РК 1",
            "2027-03-26? assignment: СРС 2. Оптимизация запросов [25] → -", "2027-04-28? exam: РК 2 [100] → РК 2",
            "-? exam: Итоговый контроль (экзамен) [100] → Экзамен",
        ],
        "outline": ["1 Введение в базы данных", "2 Реляционная алгебра"],
        "warnings": ["week_dates", "term_guessed"],
    },
    "KAZNU_FULL": {
        "course": "Алгоритмы и структуры данных | 98765 | Ахметов Болат Серикович | 5",
        "weights": ["Активность на лекциях 5", "Выполнение лабораторных заданий 20", "Самостоятельная работа 25", "Проектная и творческая деятельность 10", "Итоговый контроль (экзамен) 40"],
        "classes": [],
        "items": [
            "2026-09-18? assignment: СРО 1. Сравнение реализаций очереди [20] → Самостоятельная работа", "2026-10-12? exam: Рубежный контроль 1 [100] → -",
            "2026-11-20? assignment: СРО 2. Проект «Телефонный справочник» [25] → Самостоятельная работа", "2026-12-07? exam: Рубежный контроль 2 [100] → -",
            "-? exam: Итоговый контроль (экзамен) [100] → Итоговый контроль (экзамен)",
        ],
        "outline": ["1 Введение в анализ алгоритмов", "2 Списки и стеки", "3 Очереди и деки", "7 Хеш-таблицы", "8 Деревья поиска", "15 Обзор курса"],
    },
    "SATBAYEV": {
        "course": "Операционные системы | CSE 1234 | Ибраева Динара Маратовна | 5",
        "weights": ["Активность на лекционных обсуждениях 10", "Выполнение заданий (СРСП) 15", "Самостоятельная работа (СРС) 15", "1-я промежуточная аттестация (Midterm) 10", "2-я промежуточная аттестация (Endterm) 10", "Итоговый экзамен 40"],
        "classes": ["lecture 2 10:05-11:55 ауд. 253 ГМК", "seminar 4 14:15-15:05 ауд. 712 ГУК"],
        "items": [
            "2027-02-05? assignment: Задание 1 → Выполнение заданий (СРСП)", "2027-02-05? assignment: Самостоятельная работа 1 [5] → Самостоятельная работа (СРС)",
            "2027-02-19? assignment: Задание 2 → Выполнение заданий (СРСП)", "2027-03-05? assignment: Самостоятельная работа 2 [5] → Самостоятельная работа (СРС)",
            "2027-03-09? exam: 1-я промежуточная аттестация (Midterm) [10] → 1-я промежуточная аттестация (Midterm)", "2027-04-02? assignment: Задание 3 → Выполнение заданий (СРСП)",
            "2027-04-09? assignment: Самостоятельная работа 3 [5] → Самостоятельная работа (СРС)", "2027-04-27? exam: 2-я промежуточная аттестация (Endterm) [10] → 2-я промежуточная аттестация (Endterm)",
            "-? exam: Итоговый экзамен [40] → Итоговый экзамен",
        ],
        "outline": ["1 Введение. История ОС", "2 Процессы и потоки", "3 Планирование процессов", "9 Виртуальная память"],
    },
    "KBTU": {
        "course": "Web Development | INFT 2205 | Bekzat Nurlanov | 5",
        "term": "2027-01-18 2027-04-30",
        "weights": ["Attendance/participation 10", "Laboratory works 20", "Midterm exam 15", "Endterm exam 15", "Final exam 40"],
        "classes": ["class 1 10:00-11:50 461", "class 3 10:00-10:50 461"],
        "items": [
            "2027-02-12? assignment: SIS 1: HTML forms → -", "2027-03-05? assignment: SIS 2: REST client → -", "2027-03-08? exam: Midterm exam → Midterm exam",
            "2027-04-09? assignment: SIS 3: Authorization → -", "2027-04-26? exam: Endterm exam → Endterm exam",
        ],
        "outline": ["1 HTML and CSS", "2 JavaScript basics", "9 Node.js", "14 Deployment"],
    },
    "ENU_KAZAKH": {
        "course": "Операциялық жүйелер | OZh 2207 | Жұмабаева Әсел Қанатқызы | 5",
        "weights": ["Аралық бақылау 1 30", "Аралық бақылау 2 30", "Емтихан 40"],
        "classes": ["lecture 2 10:00-11:50 ауд. 301", "lab 4 12:00-13:50 ауд. 214"],
        "items": [
            "2027-02-05 assignment: СӨЖ 1. Процестерді талдау [20] → -", "2027-03-02 exam: Аралық бақылау 1 [100] → Аралық бақылау 1",
            "2027-03-26 18:00 assignment: СӨЖ 2. Файлдық жүйелерді салыстыру [20] → -", "2027-04-27 exam: Аралық бақылау 2 [100] → Аралық бақылау 2",
            "2027-05-12 10:00 exam: Емтихан → Емтихан",
        ],
        "outline": ["1 Операциялық жүйелерге кіріспе", "2 Процестер мен ағындар", "3 Жоспарлау алгоритмдері", "7 Жадты басқару", "10 Файлдық жүйелер", "15 Қауіпсіздік"],
    },
    "UK_HANDBOOK": {
        "course": "Operating Systems and Concurrency | COMP 2043 | Dr Helen Carter | 10",
        "weights": ["Coursework 1: Scheduler 20", "In-class test 15", "Coursework 2: Concurrency 25", "Exam 40"],
        "classes": ["lecture 1 11:00-12:00 LT1", "lecture 4 14:00-15:00 LT3", "lab 5 10:00-12:00 A32"],
        "items": [
            "2027-02-25 15:00 assignment: Coursework 1: Scheduler → Coursework 1: Scheduler", "2027-03-08 11:00? quiz: In-class test → In-class test",
            "2027-04-22 15:00 assignment: Coursework 2: Concurrency → Coursework 2: Concurrency", "-? exam: Exam → Exam",
        ],
    },
    "US_LATE_POLICY": {
        "course": "The Modern Middle East | HIST 214 | Professor Daniel Reyes | -",
        "term": "2027-01-20 2027-05-07",
        "weights": ["Papers 50", "Midterm 20", "Final 30"],
        "classes": ["class 13 10:30-11:45 Wheeler 102"],
        "items": [
            "2027-02-17 10:30 assignment: Paper 1 → Papers", "2027-03-10 10:30 exam: Midterm → Midterm",
            "2027-04-23 17:00 assignment: Paper 2 → Papers", "2027-05-13 08:00 exam: Final exam → Final",
        ],
    },
    "US_LINES": {
        "course": "Distributed Systems | CS 341 | Prof. Jane Doe | -",
        "term": "2027-01-19 2027-05-07",
        "weights": ["Programming assignments 60", "Paper summaries 10", "Midterm 10", "Final project 20"],
        "classes": ["lecture 24 13:30-14:50 Hewlett 200"],
        "items": [
            "2027-01-28 23:59 assignment: HW1 → Programming assignments", "2027-02-11 23:59 assignment: HW2 → Programming assignments", "2027-02-18 13:30 exam: Midterm → Midterm",
            "2027-03-04 assignment: HW3 → Programming assignments", "2027-03-16 17:00 project: Project proposal → Final project", "2027-04-15 23:59 assignment: HW4 → Programming assignments",
            "2027-05-04 presentation: Project presentations → Final project", "2027-05-07 assignment: Final report → Final project",
        ],
        "outline": ["- Introduction, RPC", "- Time and clocks", "- Consistency", "- Primary-backup", "- Paxos", "- Raft"],
        "warnings": ["term_guessed"],
    },
    "BOOTCAMP": {
        "course": "Frontend с нуля |  | Алина Ким | -",
        "term": "2027-02-01 2027-03-26",
        "classes": ["class 135 19:00-21:00 Zoom"],
        "items": [
            "2027-02-07 23:59 assignment: Домашка 1: сверстать лендинг → -", "2027-02-14 assignment: Домашка 2: калькулятор → -",
            "2027-02-25 18:00 project: Чекпоинт проекта → -", "2027-03-26 18:00 presentation: Защита проектов (Demo Day) → -",
        ],
        "outline": ["1 HTML и CSS", "2 JavaScript", "4 Проект", "8 Финал"],
    },
    "LAB_GROUPS": {
        "items": ["2027-02-16 lab: Лабораторная работа 1: Маятник → -", "2027-03-02 lab: Лабораторная работа 2: Упругий удар → -", "2027-03-16 lab: Лабораторная работа 3: Вязкость жидкости → -"],
    },
    "LAB_GROUPS_ONLY": {
        "items": ["2027-02-03 10:40? lab: ЛР 1. Закон Ома → -", "2027-02-17 10:40? lab: ЛР 2. RC-цепи → -", "2027-03-03 10:40? lab: ЛР 3. Трансформатор → -"],
    },
    "EMAIL": {
        "course": "Marketing Strategy | BUS 310 | Dr. Sarah Klein | -",
        "items": [
            "2027-01-22 17:00 assignment: Case memo 1 → -", "2027-02-03 quiz: Quiz 2 → -", "2027-02-12 project: Group project outline → -", "2027-03-01 14:00 exam: Midterm → -",
        ],
    },
    "TWO_LANGUAGES": {
        "course": "Деректер қоры / Базы данных | DB 2301 | Нұрланова Айгерім Серікқызы | 6",
        "weights": ["АБ 1 30", "АБ 2 30", "Емтихан (экзамен) 40"],
        "items": [
            "2027-02-05 assignment: СӨЖ 1 / СРС 1: ER-диаграмма → -", "2027-02-19 lab: Зертханалық жұмыс 1 / Лабораторная работа 1 → -",
            "2027-03-09 exam: Аралық бақылау 1 / Рубежный контроль 1 → АБ 1", "2027-04-30 assignment: СӨЖ 2 / СРС 2: жоба / проект → -",
        ],
        "outline": ["1 Кіріспе / Введение", "2 ER-модель", "4 SQL", "8 Нормалау / Нормализация", "15 Қорытынды / Итоги"],
    },
    "AITU": {
        "course": "Advanced Programming 1 | SE-2301 |  | -",
        "term": "2026-11-30 2027-02-12",
        "weights": ["1st attestation 30", "2nd attestation 30", "Final 40"],
        "items": [
            "2026-12-28? exam: 1st attestation → 1st attestation", "2027-01-01? assignment: Assignment 1 → -", "2027-01-24 23:59 assignment: Assignment 2 → -",
            "2027-02-01? exam: 2nd attestation → 2nd attestation", "2027-02-05? assignment: Assignment 3 → -",
        ],
        "outline": ["1 Go basics", "3 Interfaces", "5 Databases", "8 Concurrency", "10 Summary"],
    },
    "HSE": {
        "course": "Теория вероятностей |  | Соколов Андрей Викторович | -",
        "term": "2026-09-01 2026-10-31",
        "weights": ["Домашние задания 20", "Контрольные работы 30", "Экзамен 50"],
        "items": [
            "2026-09-20 assignment: ДЗ-1 → Домашние задания", "2026-10-04 assignment: ДЗ-2 → Домашние задания", "2026-10-10 quiz: Контрольная работа → Контрольные работы",
            "2026-10-18 assignment: ДЗ-3 → Домашние задания", "2026-10-27 10:00 exam: Экзамен → Экзамен",
        ],
    },
    "MATRIX_MARKS": {
        "course": "Calculus II | MATH 162 |  | -",
        "weights": ["Quiz 20", "Midterm exam 30", "Final exam 50"],
        "items": [
            "2026-09-07? quiz: Quiz 1 → Quiz", "2026-09-28? quiz: Quiz 2 → Quiz", "2026-10-19? exam: Midterm exam → Midterm exam", "2026-11-09? quiz: Quiz 3 → Quiz",
            "2026-11-30? quiz: Quiz 4 → Quiz", "2026-11-30? exam: Final exam → Final exam",
        ],
    },
    "CANVAS": {
        "course": "Algorithms | CS 210 |  | -",
        "items": [
            "2027-01-29 23:59 assignment: Problem Set 1 [20] → -", "2027-02-04 23:59 quiz: Quiz 1 [15] → -", "2027-02-19 23:59 assignment: Problem Set 2 [20] → -",
            "2027-03-03 10:00 exam: Midterm Exam [100] → -",
        ],
    },
    "MOODLE": {
        "course": "Компьютерные сети |  | Омарова Гульнара Сериковна | -",
        "items": [
            "2027-01-29 23:59 lab: Лабораторная работа 1. Настройка маршрутизатора → -", "2027-02-12 23:59 lab: Лабораторная работа 2. VLAN → -",
            "2027-02-17 21:00 quiz: Тест по модулю 1 → -",
        ],
    },
    "MESSENGER": {
        "course": " |  |  | -",
        "items": ["2027-01-25 assignment: ИДЗ 1 → -", "2027-02-08 assignment: ИДЗ 2 → -", "2027-02-15 quiz: КР по пределам → -", "2027-03-10 exam: Коллоквиум → -"],
    },
    "KAZNMU": {
        "course": "Анатомия человека | Ana 1202 | Ахметова Сауле Кайратовна | 5",
        "term": "2027-01-19 2027-03-23",
        "weights": ["ОРД 60", "Экзамен 40"],
        "items": [
            "2027-02-09 exam: Рубежный контроль №1 → ОРД", "2027-03-23 exam: Рубежный контроль №2 → ОРД", "2027-05-17 09:00 exam: Экзамен → Экзамен",
            "2027-05-21 09:00 exam: ОСПЭ → Экзамен",
        ],
        "outline": ["- Введение в анатомию", "- Осевой скелет", "- Череп", "- Мышцы туловища"],
    },
    "AUSTRALIAN": {
        "course": "Programming Fundamentals | COMP 1511 |  | -",
        "term": "2027-02-15 2027-04-23",
        "weights": ["Assignment 1 20", "Assignment 2 25", "Weekly labs 10", "Final exam 45"],
        "items": [
            "2027-03-12 18:00 assignment: Assignment 1 → Assignment 1", "2027-04-16 18:00 assignment: Assignment 2 → Assignment 2",
            "2027-04-30? exam: Final exam → Final exam",
        ],
    },
    "UK_PROSE": {
        "course": "Corporate Finance | BUSM 3001 | Dr Priya Nair | -",
        "term": "2027-01-25 2027-04-02",
        "weights": ["Assessment 1: Individual report 40", "Assessment 2: Group presentation 20", "Assessment 3: Final examination 40"],
        "items": [
            "2027-03-01 12:00 assignment: Assessment 1: Individual report → Assessment 1: Individual report",
            "2027-03-22? presentation: Presentations → Assessment 2: Group presentation",
            "2027-05-10? exam: Assessment 3: Final examination → Assessment 3: Final examination",
        ],
    },
    "RU_NOTICE": {
        "course": "Философия науки |  | Ли А. В. | -",
        "weights": ["Контрольная 20", "Коллоквиум 20", "Реферат с защитой 40", "Зачёт 20"],
        "items": [
            "2027-02-22? quiz: Контрольная работа → Контрольная", "2027-02-26? assignment: Тему согласовать → -",
            "2027-03-29? exam: Коллоквиум по Куну и Попперу → Коллоквиум", "2027-04-09 assignment: Реферат → Реферат с защитой",
            "2027-04-23 presentation: Защита реферата 1 → Реферат с защитой", "2027-04-30 presentation: Защита реферата 2 → Реферат с защитой",
            "2027-05-14 12:00 exam: Зачёт → Зачёт",
        ],
    },
    "US_CALENDAR": {
        "course": "Linear Algebra | MATH 240 |  | -",
        "classes": ["class 135 11:00-11:50 Room 204"],
        "items": ["2027-01-29 assignment: HW 1 → -", "2027-02-03 11:00 quiz: Quiz 1 → -", "2027-02-05 assignment: HW 2 → -", "2027-02-12 exam: Exam 1 → -"],
        "outline": ["1 Systems of equations", "1 Row reduction", "2 Vectors", "2 Matrix algebra", "2 Inverses", "3 Determinants", "3 Subspaces", "4 Bases"],
    },
    "WORKS_ACROSS": {
        "course": "Химия |  |  | -",
        "items": ["2027-02-02? lab: ЛР 1 → -", "2027-02-16? lab: ЛР 2 → -", "2027-03-02? lab: ЛР 3 → -"],
    },
    "KAZAKH_PROSE": {
        "course": "Қазақстан тарихы | HK 1101 | Сәрсенов Болат Ерланұлы | -",
        "term": "2027-01-18 None",
        "weights": ["СӨЖ 30", "Аралық бақылау 30", "Емтихан 40"],
        "items": [
            "2027-02-12 assignment: СӨЖ 1 → СӨЖ", "2027-03-08? exam: Аралық бақылау 1 → Аралық бақылау", "2027-03-26 assignment: СӨЖ 2 → СӨЖ",
            "2027-04-23 assignment: СӨЖ 3 → СӨЖ", "2027-04-26? exam: Аралық бақылау 2 → Аралық бақылау", "2027-05-14 10:00 exam: Емтихан → Емтихан",
        ],
    },
    "WEEK_CELLS": {
        "course": "История Казахстана | HIK 1201 | Касымов Ерлан Болатович | 5",
        "weights": ["РК 1 30", "РК 2 30", "Итоговый контроль 40"],
        "items": [
            "2026-09-25? assignment: СРС1. Эссе «Кочевая цивилизация» → -", "2026-10-12? quiz: Контрольная работа 1 → РК 1", "2026-10-12? exam: РК1 → РК 1",
            "2026-11-27? assignment: СРС2 → -", "2026-12-07? exam: РК2 → РК 2",
        ],
        "outline": ["1 Введение в курс", "2 Древний Казахстан", "4 Тюркские каганаты", "7 Золотая Орда", "13 Казахстан в XX веке", "15 Независимый Казахстан"],
        "warnings": ["week_dates", "term_guessed"],
    },
    "TWO_LINE_HEADER": {
        "course": "Экология |  |  | -",
        "items": ["2026-10-02 assignment: Реферат [20] → -", "2026-11-06 presentation: Презентация [20] → -", "2026-12-21 10:00 exam: Экзамен [40] → -"],
    },
    "NOT_DEADLINES_RU": {
        "course": "История | IST 1101 |  | -",
        "items": [],
    },
    "NOT_DEADLINES_EN": {
        "course": "World History | HIST 200 |  | -",
        "items": [],
    },
}  # fmt: skip


# Formulas of the final grade as universities write them → weights.
FORMULAS = {
    "Итоговая оценка = (РК1 + РК2)/2 · 0,6 + Экзамен · 0,4": "РК 1 30, РК 2 30, Экзамен 40",
    "ИО = РД×0,6 + Э×0,4, где РД = (РК1+РК2)/2": "РК 1 30, РК 2 30, Экзамен 40",
    "Рейтинг допуска (РД) = (РК1 + РК2) / 2. Итоговая оценка = РД*0.6 + ИК*0.4": "РК 1 30, РК 2 30, Итоговый контроль 40",
    "Итоговая оценка: (РК1+РК2)/2*60%+Экзамен*40%": "РК 1 30, РК 2 30, Экзамен 40",
    "Қорытынды баға = (АБ1+АБ2)/2×0,6+Емтихан×0,4": "АБ 1 30, АБ 2 30, Емтихан 40",
    "Итоговая оценка по дисциплине = (РК1+РК2)/2х0,6+ИКх0,4": "РК 1 30, РК 2 30, Итоговый контроль 40",
    "ИО = 0.6*(РК1+РК2)/2 + 0.4*Экзамен": "РК 1 30, РК 2 30, Экзамен 40",
    "Итоговая оценка в процентном содержании = (РК1+РК2)/2 · 0,6 + 0,1МТ + 0,3ИК": "РК 1 30, РК 2 30, Midterm 10, Итоговый контроль 30",
    "Final grade = (RK1 + RK2)/2 * 0.6 + Exam * 0.4": "RK 1 30, RK 2 30, Exam 40",
    "Итоговая оценка = (РК1 + РК2) · 0,3 + экзамен · 0,4": "РК 1 30, РК 2 30, Экзамен 40",
    "((Рубежный контроль 1 + Рубежный контроль 2)/2)*0,6 + Итоговый контроль*0,4 = итоговая оценка": "",  # nothing after the sign
    "Итоговая оценка: ((Рубежный контроль 1 + Рубежный контроль 2)/2)*0,6 + Итоговый контроль*0,4.": "Рубежный контроль 1 30, Рубежный контроль 2 30, Итоговый контроль 40",
    "РК1 – 30 %, РК2 – 30 %, экзамен – 40 %": "РК 1 30, РК 2 30, Экзамен 40",
    "Итоговая оценка: экзамен – 40%, РК1 и РК2 – по 30%.": "Экзамен 40, РК 1 30, РК 2 30",
    "Рейтинг допуска составляет 60 %, экзамен — 40 %.": "Рейтинг допуска 60, Экзамен 40",
    "ИО = РД · 60 % + Э · 40 %": "Рейтинг допуска 60, Экзамен 40",
    "Total = 0.3*1stAtt + 0.3*2ndAtt + 0.4*Final": "1st attestation 30, 2nd attestation 30, Final 40",
    "Оитог = 0,2·Одз + 0,3·Окр + 0,5·Оэкз, где Одз — средняя оценка за ДЗ": "Домашние задания 20, Контрольные работы 30, Экзамен 50",
    "Final score = 1st attestation (30%) + 2nd attestation (30%) + Final exam (40%)": "1st attestation 30, 2nd attestation 30, Final exam 40",
    "Оценка: посещаемость 10, СРС 20, РК 30, экзамен 40 (всего 100 баллов).": "Посещаемость 10, СРС 20, РК 30, Экзамен 40",
    "Скидка = 0,5 · цена + 0,5 · доставка": "",
}  # fmt: skip


def word_file(text: str) -> bytes:
    """The same document typed in Word: real tables, equal neighbours in a row as merged cells, headings and lists."""
    document = Document()
    rows: list[list[str]] = []
    for line in [*text.replace("**", "").split("\n"), ""]:
        if line.startswith("|"):
            if not re.fullmatch(r"[|\-: ]+", line) or not line.strip("|- :"):
                rows += [] if re.fullmatch(r"\|[-|: ]*-{3}[-|: ]*", line) else [[c.strip().replace("<br>", "\n") for c in line.strip().strip("|").split("|")]]
            continue
        if rows:
            _word_table(document, rows)
            rows = []
        if heading := re.match(r"(#+)\s*(.*)", line):
            document.add_heading(heading[2], len(heading[1]))
        elif line.startswith("- "):
            document.add_paragraph(line[2:], style="List Bullet")
        elif line.strip():
            document.add_paragraph(line)
    stream = io.BytesIO()
    document.save(stream)
    return stream.getvalue()


def _word_table(document: Document, rows: list[list[str]]) -> None:
    width = max(map(len, rows))
    table = document.add_table(rows=len(rows), cols=width)
    for i, row in enumerate(rows):
        row += [""] * (width - len(row))
        c = 0
        while c < width:
            last = c
            while last + 1 < width and row[last + 1] == row[c] and len(row[c]) > 12:
                last += 1
            cell = table.cell(i, c)
            (cell if last == c else cell.merge(table.cell(i, last))).text = row[c]
            c = last + 1
