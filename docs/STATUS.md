# Status

Read this first when continuing the work. Update it at every checkpoint.

## Done and tested

- Backend: accounts, areas, terms, courses, grades, materials, tasks, projects/roadmaps, milestones, dependencies, events with
  recurrence and exceptions, external calendars, calendar feed, planner (proposals, repair, undo, focus, forecast, today, return
  flow), goals, habits, insights, weekly review, wishlist, capture, files, pages, databases, templates, notifications, push, worker
- Engine: behavioural and randomised invariant tests in `backend/tests/test_engine.py`
- Frontend: design system, shell, command palette, capture bar, Today, Plan (day, week, month, term, proposals), Tasks, task
  panel, Courses, course page, welcome-back flow

## In progress

| Part | Where | State |
|---|---|---|
| Document import | `backend/orbit/modules/imports`, `samples/` | extractors and parsers written, service/router/tests pending |
| Search, export and restore | `backend/orbit/modules/{search,portability}` | pending |
| Assistant | `backend/orbit/modules/assistant` | providers written; tools, conversation flow, command mode pending |
| Import and onboarding screens | `frontend/src/features/{import,onboarding}` | in progress |
| Projects, roadmap map | `frontend/src/features/projects` | not started |
| Goals, insights, review, wishlist | `frontend/src/features/{goals,insights,wishlist}` | not started |
| Pages and databases editor | `frontend/src/features/pages` | not started |
| Settings, notifications, assistant panel | `frontend/src/features/{settings,notifications,assistant}` | not started |

## Before release

- Regenerate the single initial migration from the final models; test `alembic upgrade head` on an empty database and that
  models and migration agree
- Dockerfile, compose file, README, service worker, app icons, CI
- End-to-end journeys in `e2e/` with the sample documents; independent reviews of security, accessibility and visuals
