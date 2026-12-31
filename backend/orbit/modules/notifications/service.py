"""Decides what is worth a notification right now.

Nothing is queued in advance: every tick looks at the current state of the workspace, so finished, moved and deleted
things never produce a stale notice. A dedupe key per occasion makes repeated ticks harmless.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, not_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live, owned
from orbit.modules.accounts.models import LoginSession, User
from orbit.modules.accounts.preferences import Notifications, Preferences
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar.schemas import EventOut
from orbit.modules.calendar.service import FIXED_KINDS, calendar_events, on_day_at_a_time
from orbit.modules.planner import service as planner
from orbit.modules.planner.models import Proposal
from orbit.modules.work import service as work
from orbit.modules.work.models import Task

from . import links, reminders
from .language import Lang, capital, lang
from .models import Notification
from .schemas import NotificationOut, NotificationsOut

# Someone who has not opened the app for this long is on a break: only exams and their own reminders get through.
AWAY = timedelta(days=7)
# After downtime old occasions are dropped instead of arriving all at once.
LATE = timedelta(minutes=30)
LATE_DIGEST = timedelta(hours=3)
# A missed explicit reminder is still shown in the list, but no longer interrupts.
LATE_REMINDER = timedelta(hours=24)
DEADLINE_AT = time(10)
REVIEW_AT = time(18)
UNCAPPED = ("event", "reminder")


@dataclass(slots=True)
class Draft:
    """A possible notification: `at` is its natural moment, before quiet hours are considered."""

    kind: str
    key: str
    title: str
    body: str
    link: str
    at: datetime
    late: timedelta = LATE
    until: datetime | None = None  # pointless after this moment
    immune: bool = False  # delivered during quiet hours as well
    essential: bool = False  # delivered during a long absence as well
    meta: dict[str, Any] = field(default_factory=dict)


# --- when ------------------------------------------------------------------------------------------


def is_quiet(moment: datetime, prefs: Notifications) -> bool:
    """`moment` is local time. Quiet hours usually span midnight."""
    start, end, t = prefs.quiet_start, prefs.quiet_end, moment.time()
    if start == end:
        return False
    return start <= t < end if start < end else t >= start or t < end


def after_quiet(moment: datetime, prefs: Notifications) -> datetime:
    if not is_quiet(moment, prefs):
        return moment
    day = moment.date() + timedelta(days=prefs.quiet_end <= moment.time())
    return datetime.combine(day, prefs.quiet_end, moment.tzinfo)


def is_away(db: Session, user: User, now: datetime) -> bool:
    if now - (user.last_active_at or user.created_at) <= AWAY:
        return False
    # An app that stays open for weeks is never "opened" again, but its session is in use.
    used = db.scalar(select(func.max(LoginSession.last_used_at)).where(LoginSession.user_id == user.id))
    return used is None or now - used > AWAY


# --- what ------------------------------------------------------------------------------------------


def generate(db: Session, user: User, now: datetime, since: datetime | None = None) -> list[Notification]:
    """Create the notifications that are due now and return the new rows.

    `since` is the previous tick. Occasions tied to a time of day are considered once, at the first tick after their
    moment; without it (after a restart) everything within the allowed delay is considered.
    """
    prefs = user_prefs(user)
    drafts = list(_reminders(db, user, now))
    if prefs.notifications.enabled:
        away = is_away(db, user, now)
        drafts += [d for d in _proactive(db, user, prefs, now, since, away) if _timely(d, prefs, now) and (d.essential or not away)]
    return _store(db, user, prefs, drafts, now)


def catch_up(db: Session, user: User, now: datetime) -> None:
    """Reminders that came due since the last tick, so that opening ORBIT never shows less than the clock says."""
    _store(db, user, user_prefs(user), _reminders(db, user, now), now)


def _timely(draft: Draft, prefs: Preferences, now: datetime) -> bool:
    draft.at = draft.at.astimezone(clock.zone(prefs.timezone))
    if not draft.immune:
        draft.at = after_quiet(draft.at, prefs.notifications)
    return draft.at <= now < draft.at + draft.late and (draft.until is None or now <= draft.until)


def _proactive(
    db: Session, user: User, prefs: Preferences, now: datetime, since: datetime | None, away: bool
) -> Iterable[Draft]:
    p = prefs.notifications
    if p.digest and not away:
        yield from _digest(db, user, prefs, now, since)
    if p.events:
        yield from _events(db, user, prefs, now)
    if p.deadlines:
        yield from _deadlines(db, user, prefs, now, since)
    if p.weekly_review and not away:
        yield from _review(db, user, prefs, now, since)
    if p.blocks and not away:
        yield from _blocks(db, user, prefs, now)


def _is_time(at: datetime, prefs: Preferences, now: datetime, since: datetime | None, late: timedelta = LATE) -> bool:
    at = after_quiet(at, prefs.notifications)
    return at <= now < at + late and (since is None or at > since)


def _open_events(db: Session, user: User, lo: datetime, hi: datetime) -> list[EventOut]:
    """Calendar entries without exams that have already been marked as done."""
    events = calendar_events(db, user, lo, hi)
    exams = {e.task_id for e in events if e.task_id}
    if not exams:
        return events
    ahead = set(db.scalars(select(Task.id).where(Task.id.in_(exams), Task.status.in_(work.OPEN))))
    return [e for e in events if e.task_id is None or e.task_id in ahead]


def _digest(db: Session, user: User, prefs: Preferences, now: datetime, since: datetime | None) -> Iterable[Draft]:
    tz = clock.zone(prefs.timezone)
    today = now.astimezone(tz).date()
    at = clock.at(today, prefs.notifications.digest_time, tz)
    key = f"digest:{today}"
    if not _is_time(at, prefs, now, since, LATE_DIGEST) or _exists(db, user, key):
        return
    lo, hi = clock.day_bounds(today, tz)
    events = [e for e in _open_events(db, user, lo, hi) if e.end_at > now and (e.start_at >= lo or e.all_day)]
    blocks = [b for b in planner.blocks_between(db, user, now, hi) if b.status == "planned" and b.task_id]
    due = db.scalars(
        live(Task, user.id)
        .where(Task.status.in_(work.OPEN), Task.due_date >= today, Task.due_date <= today + timedelta(days=1))
        .order_by(Task.due_date, Task.due_time.nulls_last(), Task.priority.desc())
    ).all()
    due = [t for t in due if t.id not in {e.task_id for e in events}]  # an exam is among the events already
    text = lang(prefs.locale)
    focus = sum(int((b.end_at - b.start_at).total_seconds() // 60) for b in blocks)
    body = " ".join(filter(None, (_events_line(text, events, tz), _focus_line(text, focus), _due_line(text, due, today))))
    if body:
        yield Draft("digest", key, capital(text.full_date(today, today)), body, links.TODAY, at, late=LATE_DIGEST)


def _events_line(text: Lang, events: list[EventOut], tz) -> str:
    if not events:
        return ""
    kinds = {"class": 0, "exam": 0, "event": 0}
    for e in events:
        kinds[e.kind if e.kind in kinds else "event"] += 1
    line = text.join([text.count(n, kind) for kind, n in kinds.items() if n])
    first = next((e for e in events if not e.all_day), None)
    if first:
        line += text.pick(", начало в ", ", starting at ") + text.time(first.start_at.astimezone(tz))
    return line + "."


def _focus_line(text: Lang, minutes: int) -> str:
    return text.pick(f"По плану {text.duration(minutes)} работы.", f"{text.duration(minutes)} of planned work.") if minutes else ""


def _due_line(text: Lang, tasks: Iterable[Task], today: date) -> str:
    named = [f"{t.title} ({text.day(t.due_date, today)})" for t in tasks if t.due_date]
    if not named:
        return ""
    rest = len(named) - 3
    more = text.pick(f" и ещё {rest}", f" and {rest} more") if rest > 0 else ""
    return f"{text.pick('Сроки', 'Due')}: {', '.join(named[:3])}{more}."


def _events(db: Session, user: User, prefs: Preferences, now: datetime) -> Iterable[Draft]:
    p, tz, text = prefs.notifications, clock.zone(prefs.timezone), lang(prefs.locale)
    lead = timedelta(minutes=p.event_lead_min)
    today = now.astimezone(tz).date()
    grace = timedelta(minutes=2)  # a notice "at the start" has to survive the gap between two ticks
    for e in _open_events(db, user, now - grace, now + lead + timedelta(minutes=1)):
        if e.all_day:
            continue
        start, end = e.start_at.astimezone(tz), e.end_at.astimezone(tz)
        body, link = reminders.event_line(text, start, end, False, e.location, today)
        yield Draft(
            kind="event",
            key=f"event:{e.id}:{e.start_at.astimezone(clock.zone('UTC')):%Y%m%dT%H%M}",
            title=e.title,
            body=body,
            link=links.task(e.task_id) if e.task_id else link,
            at=start - lead,
            until=start + grace,
            # Waiting for the end of quiet hours must not turn "soon" into "already".
            immune=is_quiet(start, p) or after_quiet(start - lead, p) >= start,
            essential=e.kind == "exam",
            meta={"event_id": str(e.id), "start_at": e.start_at.isoformat()},
        )


def _blocks(db: Session, user: User, prefs: Preferences, now: datetime) -> Iterable[Draft]:
    tz, text = clock.zone(prefs.timezone), lang(prefs.locale)
    rows = [b for b in planner.blocks_between(db, user, now - LATE, now + timedelta(minutes=1)) if b.status == "planned"]
    for b in planner.blocks_out(db, user, rows):
        if b.task_done:
            continue
        start, end = b.start_at.astimezone(tz), b.end_at.astimezone(tz)
        yield Draft(
            kind="block",
            key=f"block:{b.id}:{b.start_at.astimezone(clock.zone('UTC')):%Y%m%dT%H%M}",
            title=text.pick("Подготовка: ", "Preparation: ") + b.title if b.kind in FIXED_KINDS else b.title,
            body=f"{text.pick('По плану', 'Planned')}: {text.span(start, end)}",
            link=links.TODAY,
            at=start,
            until=min(start + timedelta(minutes=10), end),
            meta={"block_id": str(b.id), "task_id": str(b.task_id) if b.task_id else None},
        )


def _deadlines(db: Session, user: User, prefs: Preferences, now: datetime, since: datetime | None) -> Iterable[Draft]:
    tz, text = clock.zone(prefs.timezone), lang(prefs.locale)
    local = now.astimezone(tz)
    # Quiet hours may push the notice of one day to the morning of the next.
    for today in (local.date() - timedelta(days=1), local.date()):
        at = clock.at(today, DEADLINE_AT, tz)
        if not _is_time(at, prefs, now, since):
            continue
        day = today + timedelta(days=prefs.notifications.deadline_days)
        tasks = db.scalars(
            live(Task, user.id)
            .where(Task.status.in_(work.OPEN), Task.due_date == day, Task.parent_id.is_(None), not_(on_day_at_a_time()))
            .order_by(Task.due_time.nulls_last(), Task.priority.desc(), Task.position)
        ).all()
        for t in work.tasks_out(db, user, tasks):
            yield Draft(
                kind="deadline",
                key=f"deadline:{t.id}:{t.due_date}",
                title=t.title,
                body=_deadline_body(text, t, local.date()),
                link=links.task(t.id),
                at=at,
                essential=t.kind in FIXED_KINDS,
                meta={"task_id": str(t.id), "due_date": day.isoformat()},
            )


def _deadline_body(text: Lang, t, today: date) -> str:
    when = capital(text.in_days((t.due_date - today).days)) + f", {text.date(t.due_date, today)}"
    if t.due_time:
        when += f", {text.time(t.due_time)}"
    left = max(0, t.expected_min - t.spent_min)
    if not left:
        return when
    work_left = text.pick(f"осталось около {text.duration(left)}", f"about {text.duration(left)} left")
    planned = text.pick(f"в плане {text.duration(t.planned_min)}", f"{text.duration(t.planned_min)} planned")
    return " · ".join([when, work_left, planned if t.planned_min else text.pick("пока не в плане", "not planned yet")])


def _review(db: Session, user: User, prefs: Preferences, now: datetime, since: datetime | None) -> Iterable[Draft]:
    """On the last evening of the user's week, if the week held anything or the next one does."""
    from orbit.modules.insights.service import review

    tz, text = clock.zone(prefs.timezone), lang(prefs.locale)
    local = now.astimezone(tz)
    for today in (local.date() - timedelta(days=1), local.date()):
        week = clock.week_start(today, prefs.week_start)
        at = clock.at(today, REVIEW_AT, tz)
        if (today - week).days != 6 or not _is_time(at, prefs, now, since):
            continue
        key = f"review:{week}"
        if _exists(db, user, key):
            continue
        data = review(db, user, week)
        if not (data.done or data.focus or data.ahead or data.carried):
            continue
        facts = []
        if data.done:
            done = text.count(len(data.done), "task")
            facts.append(text.pick(f"Сделано: {done}", f"{done} done"))
        if data.focus:
            facts.append(text.pick(f"в фокусе {text.duration(data.focus)}", f"{text.duration(data.focus)} of focus"))
        if data.ahead:
            ahead = text.count(len(data.ahead), "deadline")
            facts.append(text.pick(f"на следующей неделе {ahead}", f"{ahead} next week"))
        if data.carried:
            facts.append(text.pick(f"ждут решения: {len(data.carried)}", f"{len(data.carried)} to decide on"))
        title = text.pick("Неделя заканчивается", "The week is ending")
        yield Draft("review", key, title, capital(" · ".join(facts)), links.REVIEW, at)


def _reminders(db: Session, user: User, now: datetime) -> Iterable[Draft]:
    for item in reminders.due(db, user, now):
        if now - item.at < LATE_REMINDER:
            yield Draft(
                kind="reminder",
                key=f"reminder:{item.reminder.id}:{item.at.astimezone(clock.zone('UTC')):%Y%m%dT%H%M}",
                title=item.title,
                body=item.body,
                link=item.link,
                at=item.at,
                meta={"reminder_id": str(item.reminder.id)},
            )


def plan_repaired(db: Session, user: User, proposal: Proposal, now: datetime) -> list[Notification]:
    """Tell the user what autopilot changed; the link leads to the diff and its undo."""
    prefs = user_prefs(user)
    if not prefs.notifications.enabled or is_away(db, user, now):
        return []
    text = lang(prefs.locale)
    counts = (
        (proposal.summary.get("new", 0), "добавлено", "added"),
        (proposal.summary.get("moved", 0), "перенесено", "moved"),
        (len(proposal.summary.get("removed", [])), "убрано", "removed"),
    )
    body = capital(", ".join(f"{text.pick(ru, en)}: {n}" for n, ru, en in counts if n))
    draft = Draft(
        kind="plan",
        key=f"plan:{proposal.id}",
        title=text.pick("План подправлен", "Plan adjusted"),
        body=body,
        link=links.proposal(proposal.id),
        at=now,
        meta={"proposal_id": str(proposal.id)},
    )
    return _store(db, user, prefs, [draft], now)


# --- storing ---------------------------------------------------------------------------------------


def _exists(db: Session, user: User, key: str) -> bool:
    return db.scalar(select(Notification.id).where(Notification.user_id == user.id, Notification.dedupe_key == key)) is not None


def _store(db: Session, user: User, prefs: Preferences, drafts: Iterable[Draft], now: datetime) -> list[Notification]:
    drafts = list(drafts)
    if not drafts:
        return []
    room = prefs.notifications.daily_cap - _delivered_today(db, user, prefs, now)
    created: list[Notification] = []
    for d in drafts:
        capped = d.kind not in UNCAPPED
        if capped and room <= 0:
            continue
        row_id = db.scalar(
            insert(Notification)
            .values(
                id=uuid.uuid4(), user_id=user.id, kind=d.kind, title=d.title[:300], body=d.body, link=d.link, meta=d.meta,
                dedupe_key=d.key, deliver_at=d.at,
            )
            .on_conflict_do_nothing(index_elements=["user_id", "dedupe_key"])
            .returning(Notification.id)
        )  # fmt: skip
        if row_id is None:
            continue
        room -= capped
        created.append(db.get_one(Notification, row_id))
    db.flush()
    return created


def _delivered_today(db: Session, user: User, prefs: Preferences, now: datetime) -> int:
    tz = clock.zone(prefs.timezone)
    lo, hi = clock.day_bounds(now.astimezone(tz).date(), tz)
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.user_id == user.id, Notification.kind.not_in(UNCAPPED),
                Notification.deliver_at >= lo, Notification.deliver_at < hi,
            )
        )
        or 0
    )  # fmt: skip


# --- reading ---------------------------------------------------------------------------------------


def _delivered(user: User):
    return select(Notification).where(Notification.user_id == user.id, Notification.deliver_at <= clock.now())


def unread(db: Session, user: User) -> int:
    stmt = _delivered(user).where(Notification.read_at.is_(None))
    return db.scalar(select(func.count()).select_from(stmt.subquery())) or 0


def listing(db: Session, user: User, limit: int, before: datetime | None) -> NotificationsOut:
    stmt = _delivered(user)
    if before:
        stmt = stmt.where(Notification.deliver_at < before)
    rows = db.scalars(stmt.order_by(Notification.deliver_at.desc(), Notification.created_at.desc()).limit(limit))
    return NotificationsOut(items=[NotificationOut.model_validate(n) for n in rows], unread=unread(db, user))


def mark_read(db: Session, user: User, ids: list[uuid.UUID] | None) -> int:
    """Mark the given notifications as read, or everything delivered so far when `ids` is None."""
    now = clock.now()
    stmt = update(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None), Notification.deliver_at <= now
    )
    if ids is not None:
        stmt = stmt.where(Notification.id.in_(ids))
    db.execute(stmt.values(read_at=now).execution_options(synchronize_session=False))
    return unread(db, user)


def remove(db: Session, user: User, notification_id: uuid.UUID) -> None:
    db.delete(owned(db, Notification, notification_id, user.id))
