# Status

Read this first when continuing the work. Update it at every checkpoint.

**Version 1.1: the program and every browser can share one workspace.** Version 1.0 was feature-complete. Everything below exists, is connected to the rest and is covered by tests.

| Area | Backend (`backend/orbit/modules`) | Interface (`frontend/src/features`) |
|---|---|---|
| Accounts, sessions, optional second step of signing in, preferences | `accounts` | `auth`, `onboarding`, `settings` |
| Today, plan, focus, return after a break | `planner`, engine in `planning/engine.py` | `today`, `plan` |
| Tasks, capture | `work`, `capture`, `nlp/` | `tasks` |
| Courses, grades, terms, materials | `study` | `courses` |
| Projects, roadmaps (board, list, map, timeline, table) | `work` | `projects` |
| Calendar, external calendars, feed | `calendar` | `plan`, `settings` |
| Goals, habits | `rhythm` | `goals` |
| Insights, recommendations, weekly review | `insights` | `insights` |
| Pages, databases, templates, history | `pages`, `files` | `pages` |
| Import of documents, sample workspace | `imports`, documents in `samples/` | `import`, `onboarding` |
| Assistant: with a model or rule-based | `assistant` | `assistant` |
| Reminders, notifications, web push | `notifications` | `notifications` |
| Wishlist and budget | `wishlist` | `wishlist` |
| Live changes between devices | `live`, `core/changes.py` | `lib/live.ts`, `settings/Sync` |
| The program on its own or connected to a server | `desktop/main.mjs`, `remote.mjs` | `lib/desktop.ts`, `settings/Sync` |
| Search, export and restore, trash | `search`, `portability`, `home` | `app/CommandPalette`, `settings` |

## How it is checked

- `backend/tests` (`uv run pytest -n 4`): behaviour through HTTP; randomised invariants of the scheduler, of changes to a series of
  events (`test_calendar_random.py`) and of undo (`test_undo_random.py`; `ORBIT_SEEDS=300` tries more); isolation of accounts for
  every address (`test_isolation.py`); migrations against models and on data of the first days; translations of every code
- `frontend` (`npm run check`): types, lint, pure logic
- `e2e` (`npm test`): twenty-one journeys against the container image, seven of them with several devices, tablets and without a network
- `desktop/smoke.mjs` uses the packaged program: first start, a PDF, closing, a crash, nothing left running, connecting
  to a server and back (workflow "Desktop")
- CI runs all three (`.github/workflows/ci.yml`)
- By hand before 1.0: independent reviews of security (19 findings), of the first use (22) and twice of the latest changes (14 and
  12), all fixed; the image upgraded on a server with data; `deploy/` tried from a home computer to a server behind HTTPS, with a
  backup, the loss of everything and a restore (a certificate of the internal authority; a public one needs a real domain);
  every screen in Russian and English, light and dark, desktop and phone; an account with three years of data (5,000 tasks, 600
  pages): every request under 250 ms, ticking one of 500 tasks without a noticeable pause on a CPU slowed down four times

## Known limits

- AI providers and push services were tested against local stand-ins that speak their protocols, not against the real services
- Scanned PDFs without a text layer are recognised as such and refused; there is no OCR
- Equations of Word notes become LaTeX (in pages: text between dollar signs); in tables and in PDFs they stay plain text
- One process serves everything; several workers are possible (`ORBIT_WORKERS`), the background jobs then run in one of them

- Connected to a server and without a network, the program and the browser show the last known state but cannot change it

## Ideas for later

- Two-way calendar sync (CalDAV, Google), shared workspaces, OCR for scans, native share sheets for iOS
