# ORBIT — working guide

Personal planning, learning and life-management platform. Russian is the default language, English is supported.
Read `docs/STATUS.md` first: it says what is done and what is next. Design rules live in `docs/design.md`,
architecture and decisions in `docs/architecture.md`.

## Layout

- `backend/` — Python 3.13, FastAPI, SQLAlchemy 2 (sync), PostgreSQL, Alembic. Managed with `uv`.
  - `orbit/core` — config, clock, db, errors, security, deps
  - `orbit/planning/engine.py` — the scheduler. Pure logic, no database, deterministic
  - `orbit/nlp` — date and quick-add parsing (ru/en), no external services
  - `orbit/modules/<domain>/` — `models.py`, `router.py`, `service.py`. A package with `router.py` is mounted automatically
- `frontend/` — Vite, React, TypeScript, Tailwind. Single-page app served by the backend in production
- `desktop/` — the program for a computer (Electron): the same interface with its own server inside, or connected to one
- `samples/` — realistic documents used by the demo workspace and by tests
- `e2e/` — Playwright user journeys

## Commands

```bash
# backend (from backend/)
uv sync && uv run alembic upgrade head
uv run uvicorn orbit.main:app --reload --port 8000 --timeout-graceful-shutdown 1   # open windows hold a connection
uv run pytest -n 4            # each run creates its own database; set ORBIT_TEST_SUFFIX to run suites in parallel
uv run ruff check . --fix

# frontend (from frontend/)
npm install && npm run dev    # http://localhost:5173, proxies /api to :8000
npm run api                   # regenerate src/api/schema.d.ts from the backend's OpenAPI
npm run check                 # typecheck + lint + unit tests
```

## Rules that keep the product coherent

1. **One unit of work.** Assignments, exams, project tasks and roadmap steps are all `Task` rows. Never add a parallel
   "assignment" or "step" table. Exams and quizzes are tasks whose `due_date`/`due_time` is the event itself and whose
   `duration_min` is how long it lasts; `estimate_min` is preparation effort.
2. **Projects and roadmaps are one table** (`Project.kind`), with shared milestones, dependencies and views.
3. **The user stays in control.** Generated schedules are `Proposal`s with reasons and a diff. Blocks moved by hand are
   pinned. Assistant changes are `Action`s that wait for approval and record undo data.
4. **No guilt.** Neutral wording ("прошёл срок", not "просрочено!"), no red counters, no broken streaks.
5. **Works without AI.** Every feature needs a deterministic path. AI only improves it.
6. **No double entry.** Link to an existing record instead of asking for the same data again.

## Backend conventions

- Time: `orbit.core.clock.now()` only, never `datetime.now()`. Tests move it with the `X-Orbit-Now` header.
  Deadlines are wall-clock `due_date` + optional `due_time` in the user's timezone; events are `timestamptz` + timezone name.
- Endpoints are sync `def`, take `user: Me, db: Db`, and call `db.commit()` explicitly before returning.
- Every row is loaded with `owned(db, Model, id, user.id)`; client-supplied references are checked with `check_ref`.
- Errors: raise `OrbitError("code", **params)`; the frontend translates codes. Never return prose from the server.
- Response and request bodies are Pydantic models. Patches use `model_dump(exclude_unset=True)`.
- Changes are announced with the commit by themselves (`core/changes.py`). A session made outside a request calls `made_by`;
  a new table gets a line in `SHOWN_IN` (`frontend/src/lib/live.ts`). A `GET` never changes anything, or windows would wake each other.
- Soft-deleted tables use `live(Model, user.id)`.
- Router tag + function name form the operation id, so function names must be unique inside a module.
- Tests go through HTTP with the `api` fixture (`tests/conftest.py`); pure logic is tested directly.
- Comments explain why, not what. No model or vendor names in code comments or commits.
