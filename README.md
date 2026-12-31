# ORBIT

Учёба, проекты и жизнь в одном плане. A personal planning, learning and life-management platform that you host yourself.

Drop in your syllabi, timetable, learning roadmap and project notes, say when you like to work, and get a realistic,
editable plan for the week and an honest outlook for the whole semester. Russian by default, English included.

![Today: the day as an arc, the schedule and what is due](docs/images/today.webp)

| The week as a proposal | A roadmap as a map | On the phone |
|---|---|---|
| ![The week with a proposed plan](docs/images/plan.webp) | ![A learning roadmap in the dark theme](docs/images/roadmap.webp) | <img src="docs/images/phone.webp" alt="Today on the phone" width="200"> |

## What it does

- **Reads your documents.** PDF, DOCX, XLSX, CSV, ICS, Markdown and plain text become courses, deadlines, grading schemes,
  classes and steps. Everything is shown for review first, and a whole import can be undone.
- **Plans with you, not for you.** A plan is a proposal with reasons. Exam preparation is spread out, long-term projects get
  protected time, days are never overfilled, and what does not fit is said plainly. Repairs move only what they must.
- **Keeps everything connected.** Assignments, exams, project tasks and roadmap steps are the same kind of thing, so progress,
  time and planning work across all of them. Nothing is entered twice.
- **Pages and databases** with blocks, formulas, templates, views, history and live task lists inside documents.
- **Welcomes you back.** After two weeks away it asks a handful of questions with sensible answers already chosen and builds a
  lighter plan. No red counters, no broken streaks.
- **Works without AI.** Import, capture, planning and a command mode of the assistant are rule-based. Connect Anthropic, OpenAI
  or a local model if you like; every change it proposes waits for your approval.
- **Yours.** One container and a database. Full export and restore, no trackers, no external requests unless you configure them.

## Run it

```bash
docker compose up -d
```

Open http://localhost:8000 and create the first account; after that, sign-up is closed (`ORBIT_SIGNUP` changes this). To look
around first, take the sample semester that the second step offers (also in Settings → Data); one button removes it again.
Settings such as port, public address and an optional AI provider go into `.env`, see `.env.example`.

**On a server.** `./deploy/setup.sh orbit.example.com` starts it with HTTPS, which browsers also require for notifications and for
installing ORBIT as an app. Behind a proxy of your own set `ORBIT_PUBLIC_URL=https://…` and tell ORBIT which proxy to trust,
otherwise all visitors look like one to the sign-in limits: `FORWARDED_ALLOW_IPS=172.16.0.0/12` for a proxy on the same machine as
the container (that is how Docker presents it), or the address of the proxy.

**Backups and moving.** `./deploy/backup.sh` saves the whole instance, `./deploy/restore.sh` puts it back, also on another computer;
[deploy/README.md](deploy/README.md) has the details. Settings → Data → Download everything gives each person an archive of their own.

**Updates.** `git pull && docker compose up -d --build`. The database is migrated at start.

## As a program

`desktop/` turns ORBIT into a program for a computer, with its own database inside: no Docker, no account, no password. The
workflow "Desktop" (Actions → Desktop → Run workflow) builds and tries it on Windows and macOS and keeps the installers as
downloads of its run; they are not signed, so the system asks once whether to open them. Everything is stored in
`%LOCALAPPDATA%\ORBIT` or `~/Library/Application Support/ORBIT` and stays there when the program is updated or removed.

## On every device

ORBIT in a browser is the whole ORBIT, on a computer, a tablet and a phone, and can be installed there as an app (Settings → Sync).
The program can join in: Settings → Sync → Connect takes the address of your server and your account, brings the data of the computer
along if you like, and from then on both show the same workspace. What changes in one place appears in the others at once.
Disconnecting takes everything back to the computer. This needs ORBIT on a server with HTTPS, see above; a program that is not
connected keeps working on its own.

## Develop

Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 22+, PostgreSQL 15+.

```bash
createuser orbit --createdb --pwprompt && createdb -O orbit orbit      # password: orbit
cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn orbit.main:app --reload
cd frontend && npm install && npm run dev                              # http://localhost:5173
```

`CLAUDE.md` is the working guide, `docs/architecture.md` explains the decisions, `docs/design.md` the design language and
`docs/STATUS.md` the current state.
