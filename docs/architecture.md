# Architecture and decisions

One FastAPI process serves the JSON API and the built single-page app; PostgreSQL holds everything except uploaded
files, which live on disk. There is nothing else to run: no Node server, no Redis, no queue.

```
browser ── SPA (React, TanStack Query)
   │  /api (JSON, SSE for the assistant)
FastAPI ── modules/* ── PostgreSQL
   │          ├─ planning/engine.py   pure scheduler
   │          ├─ nlp/                 pure date and phrase parsing
   │          └─ worker thread        reminders, push, calendar refresh, clean-up (one leader through a database lock)
   └─ data_dir: files/, secret.key, vapid.pem
```

## Decisions

**SPA instead of Next.js.** Every screen is private and interactive, so server rendering would add a second server and a
network round trip to every navigation without giving anything back. A static bundle makes navigation instant and keeps
deployment to one container plus a database.

**One `Task` for everything.** Assignments, exams, project tasks and roadmap steps share one table. This is what makes
planning, progress, time tracking and analytics work across the whole product without entering anything twice.

**Projects and roadmaps are one entity** with a different default view, so a roadmap can be worked as a board and a
project can be seen as a map.

**Proposals, not automation.** People leave auto-schedulers because plans keep reshuffling without an explanation. Here a
plan is a proposal with reasons and a diff. Repairs keep every block that still works; only blocks standing before a
threatened deadline give way; a full rebuild happens on request. Blocks moved by hand are pinned. Applying is one
transaction and can be undone.

**On a day or by a day.** "Homework for Friday" is better done before Friday, "call mum on Friday" belongs to Friday. Both are
tasks: the second has the same start and due date (`work.service.is_on_day`), takes a quarter of an hour unless said otherwise,
stands on the calendar when it has a time and is placed on its own day when it has none. Capture tells them apart by wording.

**Weekly norms give way.** Protected hours for a project are a wish, not a deadline. They are planned after dated work, shown
paler in the semester view, and never make a week count as dense.

**Honest capacity.** Days are never filled beyond the chosen focus limit (at most 25 % more under deadline pressure).
What does not fit is reported with the missing amount and concrete ways out.

**Deterministic core, optional AI.** Import, capture, planning, recommendations and a command mode of the assistant work
from rules. A model improves import and conversation when configured. Providers sit behind `assistant/providers/base.py`;
there is one adapter for Anthropic and one for any OpenAI-compatible endpoint, which also covers local models.

**The assistant proposes `Action`s.** Write tools never run directly: they produce a preview, wait for approval and record
how to undo. Text from documents is data, never instructions.

**Documents are read by rules first.** `modules/imports` extracts text and tables, classifies the document and parses it into an
editable draft with the source line and a confidence for every date. Applying a draft is one change that can be undone; tasks
that have been done, graded or worked on by then stay. The same document again updates its course and doubles nothing. If a
model is configured, it reads only documents that left doubts (or on request), and what it returns is checked against the text:
a line it cannot quote is marked for review.

**Offline means honest.** The service worker keeps the last answers for the day, the week, tasks, courses and pages. Without a
connection the app opens with them and says how old they are; changes fail at once with a clear message instead of waiting in
a tab. Page texts are the exception: the editor keeps a local copy until the server has them. Signing out empties the cache.

**One day of a series.** A changed occurrence (`EventException`) stores only what differs, so the rest keeps following when the
series is moved or renamed. Time, title, place and notes can differ; the rhythm and the kind belong to the series. The client
sends only the fields that were changed: otherwise the words of one day would become those of all. "All" means what was entered
for that day, so every occurrence gets this time. `core/rrules.moved` decides what a rhythm becomes: "the 25th" turns into "the
26th", "the third Monday" into "the third Tuesday", and of Monday and Wednesday only the day that was moved changes. If it gets
another hour as well, it leaves for a series of its own, and Wednesday stays as it was. "The 31st" is the last day where a month
has none. `tests/test_calendar_random.py` tries random series and changes against what must hold afterwards.

**Undo is an answer that goes back.** Finishing a task also counts time, frees planned blocks, stops a timer, closes subtasks and
brings the next occurrence. The answer lists all of it in `undo`, and `reopen` takes that object as it is; deleting and restoring
work the same way. What somebody has worked with in the meantime stays. `tests/test_undo_random.py` tries random actions: afterwards
tasks, planned and counted time, reminders and the timer have to be exactly as before.

**One change at a time.** A second tab, a double click and the background worker would otherwise act on the same state. Endpoints
that move the plan or a task take the person's lock first (`Turn` in `core/deps.py`, `one_at_a_time` in `core/db.py`).

**Wall-clock deadlines.** `due_date` + `due_time` are what the syllabus says, in the user's timezone. Recurring events keep
their local time across daylight-saving changes.

**Neutral about the past.** Missed blocks become history when a new plan is applied. After five days of absence the
welcome-back flow offers a decision for each passed deadline and rebuilds the plan with lighter first days.

**One workspace, not two copies.** The browser and the program share a workspace by using the same server, not by copying changes
between databases. Two databases that both accept changes would need rules for conflicts in forty tables, and a planner that
rearranges the day in both would produce them all the time. So the program either works on its own or is a window to a server;
the data moves as an archive (`portability`) when somebody switches. The price: connected and without a network, the program
shows what it knew last, as a browser does, and cannot change it.

**News names tables, not content.** `core/changes.py` collects what a session writes and announces it with the commit through
PostgreSQL's `NOTIFY`: nothing for a rollback, and heard by every server process. `/api/live` passes the names on to the open
windows of the person, and `lib/live.ts` loads what shows these tables. No second description of the data can get out of step
with the first, and who may see what is still decided in one place. A window skips its own changes (`X-Orbit-Client`), gives
its connection back after a minute in the background, and after any gap loads everything it shows.

## Security

A second step of signing in is optional (`accounts/two_factor.py`): codes of an authenticator app or recovery codes, each of which works
once. The secret is encrypted, of the recovery codes only hashes are kept, and it is on only after the app has shown a first code.
Signing in answers `code_needed` when the password was right, and the same request is sent again with `code`.

Sessions are opaque tokens in an HttpOnly, SameSite=Lax cookie, stored hashed; passwords use Argon2. Writes are accepted
only from the same origin. A strict CSP forbids inline scripts. Uploads are typed by content, served as downloads or
from a small allow-list in a sandbox. Addresses given by users (calendars, AI endpoints, push) may not lead into the
server's network: `core/outbound.py` looks a name up once, checks every address and connects to exactly that one, with one
deadline for the whole request. AI keys are encrypted at rest and never returned. Every query is scoped to the owner; isolation is
tested per module.

What strangers can send is bounded: bodies by size before they are read, repetition rules by what they can expand to, documents
by the length of their lines and tables, so that the time to read one grows with its size and not faster.

The interface may ask the program for four things (`desktop/bridge.cjs`), and only from the page the window shows. Passwords leave
the computer over HTTPS only. A server cannot destroy the data of the program: before it takes over a workspace, a copy of its own
goes to `copies/`.

A person can keep
only a few slow jobs running at once (`Slots`). `tests/test_safety.py` holds a case for each of these.

## Long lists

An account of several years holds thousands of tasks. Lists therefore begin with a few screens and grow while one scrolls
(`lib/growing.tsx`), and rows take the names and colours of courses from one provider (`WithNames` in `app/session.tsx`) that
changes only when a name does. Rows are memoised: pass them stable functions.

## The program for a computer

`desktop/main.mjs` (Electron) starts PostgreSQL and the server from its own resources, on ports of this machine only, creates the
one account with a password nobody has to know, and shows the interface. `prepare.mjs` collects the parts, `serve.py` ends the
server when the program is gone, `smoke.mjs` uses the finished program. The interface hides accounts and passwords there
(`lib/desktop.ts`), unless the program is connected to a server (`remote.mjs`): then it starts neither of the two and shows that
server, with accounts and passwords. Messages of the bell are shown by the program itself, because there is no push service.

## Extending

- A new backend module is a package in `orbit/modules` with `router.py`; it is mounted automatically. Add its models to
  `modules/models.py` and create a migration: `uv run alembic revision --autogenerate -m "…"`. Never edit one that has been
  pushed: a server records only its number and would never see the change. `tests/test_migrations.py` compares the result with the
  models and upgrades a database of the first days with its data.
- A new table must belong to a user, directly or through a parent: export, restore and account removal find it by that, and
  `tests/test_portability.py` fails until it is covered.
- An integration (Google Calendar, a messenger, Notion) is a module as well: its table holds the connection of a person, with secrets
  through `core/security.encrypt`; requests go out through `core/outbound.py`; what it brings becomes ordinary tasks and events, as
  `calendar/sources.py` does with subscribed calendars. `changes.subscribe` tells it at once when something of a person has changed.
  It calls in every server process, so the work itself belongs to the background worker, of which only one is active.
- A new error code needs a text in both dictionaries (`errors` in `i18n/*/common.ts`); `tests/test_codes.py` checks it.
- A new assistant ability is one tool in `modules/assistant/tools/`, with a preview and undo; AI and command mode share it.
- A new import format is an extractor in `modules/imports/extract.py`; parsers work on the extracted text and tables.
- A new language is one dictionary per file in `frontend/src/i18n`, checked by the compiler against the Russian shape.

## Checks

- `backend`: `uv run pytest -n 4` (pure logic directly, everything else through HTTP against a real PostgreSQL), `ruff`
- `frontend`: `npm run check` (types, lint, unit tests of pure logic)
- `e2e`: journeys through the real interface with the documents in `samples/`: from five syllabi, a timetable, a roadmap and a
  project to a semester plan; progress and undo; an unexpected appointment; reminders; two weeks away; archive and restore; a
  phone in English. `npm test` starts the container image with a movable clock (`ORBIT_ENV=test`); `ORBIT_URL` points it at a
  server that is already running that way.
