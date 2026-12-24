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

**Honest capacity.** Days are never filled beyond the chosen focus limit (at most 25 % more under deadline pressure).
What does not fit is reported with the missing amount and concrete ways out.

**Deterministic core, optional AI.** Import, capture, planning, recommendations and a command mode of the assistant work
from rules. A model improves import and conversation when configured. Providers sit behind `assistant/providers/base.py`;
there is one adapter for Anthropic and one for any OpenAI-compatible endpoint, which also covers local models.

**The assistant proposes `Action`s.** Write tools never run directly: they produce a preview, wait for approval and record
how to undo. Text from documents is data, never instructions.

**Wall-clock deadlines.** `due_date` + `due_time` are what the syllabus says, in the user's timezone. Recurring events keep
their local time across daylight-saving changes.

**Neutral about the past.** Missed blocks become history when a new plan is applied. After five days of absence the
welcome-back flow offers a decision for each passed deadline and rebuilds the plan with lighter first days.

## Security

Sessions are opaque tokens in an HttpOnly, SameSite=Lax cookie, stored hashed; passwords use Argon2. Writes are accepted
only from the same origin. A strict CSP forbids inline scripts. Uploads are typed by content, served as downloads or
from a small allow-list in a sandbox. Addresses given by users (calendars, AI endpoints, push) may not lead into the
server's network. AI keys are encrypted at rest and never returned. Every query is scoped to the owner; isolation is
tested per module.

## Extending

- A new backend module is a package in `orbit/modules` with `router.py`; it is mounted automatically. Add its models to
  `modules/models.py` and create a migration.
- A new assistant ability is one entry in `modules/assistant/tools.py`; both AI and command mode can use it.
- A new import format is an extractor in `modules/imports/extract.py`; parsers work on the extracted text and tables.
- A new language is one dictionary per file in `frontend/src/i18n`, checked by the compiler against the Russian shape.
