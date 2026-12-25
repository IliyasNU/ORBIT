from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from orbit.core import clock
from orbit.core.db import check_ref, live, owned
from orbit.core.deps import Db, Me
from orbit.core.errors import OrbitError
from orbit.modules.areas.models import Area
from orbit.modules.calendar.models import Event
from orbit.modules.calendar.service import expand
from orbit.modules.files.models import File
from orbit.modules.pages.models import Page
from orbit.modules.rhythm.models import Goal
from orbit.modules.work import service as work
from orbit.modules.work.models import Project, Task

from . import service
from .models import Course, GradeComponent, Material, Term
from .schemas import (
    ClassSeries,
    ComponentIn,
    CourseDetail,
    CourseIn,
    CourseOut,
    CoursePatch,
    MaterialIn,
    MaterialOut,
    MaterialPatch,
    TermIn,
    TermOut,
)

router = APIRouter(prefix="/api", tags=["study"])

_COURSE_REFS = {"term_id": Term, "area_id": Area, "goal_id": Goal, "page_id": Page}
_MATERIAL_REFS = {"course_id": Course, "project_id": Project, "task_id": Task, "file_id": File, "page_id": Page}


def _check(db: Db, user: Me, refs: dict, data: dict) -> None:
    for key, model in refs.items():
        if data.get(key):
            check_ref(db, model, data[key], user.id)


# --- terms -----------------------------------------------------------------------------------------


@router.get("/terms")
def list_terms(user: Me, db: Db) -> list[TermOut]:
    rows = db.scalars(select(Term).where(Term.user_id == user.id).order_by(Term.start_date.desc()))
    return [TermOut.model_validate(t) for t in rows]


@router.post("/terms", status_code=201)
def create_term(body: TermIn, user: Me, db: Db) -> TermOut:
    row = Term(user_id=user.id, **body.model_dump(mode="json", include={"breaks"}), **body.model_dump(exclude={"breaks"}))
    db.add(row)
    db.commit()
    return TermOut.model_validate(row)


@router.put("/terms/{term_id}")
def update_term(term_id: uuid.UUID, body: TermIn, user: Me, db: Db) -> TermOut:
    row = owned(db, Term, term_id, user.id)
    for k, v in body.model_dump(exclude={"breaks"}).items():
        setattr(row, k, v)
    row.breaks = body.model_dump(mode="json")["breaks"]
    db.commit()
    return TermOut.model_validate(row)


@router.delete("/terms/{term_id}", status_code=204)
def delete_term(term_id: uuid.UUID, user: Me, db: Db) -> None:
    db.delete(owned(db, Term, term_id, user.id))
    db.commit()


# --- courses ---------------------------------------------------------------------------------------


@router.get("/courses")
def list_courses(user: Me, db: Db) -> list[CourseOut]:
    rows = db.scalars(live(Course, user.id).order_by(Course.archived, Course.position, Course.created_at)).all()
    return service.courses_out(db, user, rows)


@router.post("/courses", status_code=201)
def create_course(body: CourseIn, user: Me, db: Db) -> CourseOut:
    data = body.model_dump()
    _check(db, user, _COURSE_REFS, data)
    data["color"] = data["color"] or service.new_course_color(db, user)
    if data["term_id"] is None and (term := service.current_term(db, user)):
        data["term_id"] = term.id
    row = Course(user_id=user.id, position=work.next_position(db, user, Course), **data)
    db.add(row)
    db.commit()
    return service.courses_out(db, user, [row])[0]


@router.get("/courses/{course_id}")
def get_course(course_id: uuid.UUID, user: Me, db: Db) -> CourseDetail:
    course = owned(db, Course, course_id, user.id)
    tasks = db.scalars(
        live(Task, user.id)
        .where(Task.course_id == course.id)
        .order_by(Task.due_date.nulls_last(), Task.due_time.nulls_last(), Task.position)
    ).all()
    materials = db.scalars(
        select(Material).where(Material.course_id == course.id).order_by(Material.position, Material.created_at)
    )
    now = clock.now()
    events = db.scalars(
        live(Event, user.id).where(Event.course_id == course.id, Event.rrule.is_not(None)).order_by(Event.start_at)
    ).all()
    # Of a series that was divided in the middle of a term the first half is over. A course that is over still shows its classes.
    events = [e for e in events if e.until is None or e.until > now] or events
    ahead: dict[uuid.UUID, datetime] = {}
    for x in expand(db, user, now, now + timedelta(days=35)) if events else ():
        if x.start_at > now:
            ahead.setdefault(x.id, x.start_at)
    return CourseDetail(
        course=service.courses_out(db, user, [course])[0],
        tasks=work.tasks_out(db, user, tasks),
        materials=[MaterialOut.model_validate(m) for m in materials],
        classes=sorted((_series(e, now, ahead.get(e.id)) for e in events), key=lambda c: (c.weekdays[0], c.start)),
    )


def _series(e: Event, now: datetime, following: datetime | None) -> ClassSeries:
    tz = clock.zone(e.timezone)
    first = e.start_at.astimezone(tz).date()
    days = {"MO": 1, "TU": 2, "WE": 3, "TH": 4, "FR": 5, "SA": 6, "SU": 7}
    by = next((p[6:].split(",") for p in (e.rrule or "").split(";") if p.startswith("BYDAY=")), [])
    weekdays = [days[d[-2:]] for d in by if d[-2:] in days] or [e.start_at.astimezone(tz).isoweekday()]
    return ClassSeries(
        id=e.id,
        next_at=following,
        begins=first if first > now.astimezone(tz).date() else None,
        title=e.title,
        weekdays=weekdays,
        start=e.start_at.astimezone(tz).strftime("%H:%M"),
        end=e.end_at.astimezone(tz).strftime("%H:%M"),
        location=e.location,
    )


@router.patch("/courses/{course_id}")
def update_course(course_id: uuid.UUID, body: CoursePatch, user: Me, db: Db) -> CourseOut:
    row = owned(db, Course, course_id, user.id)
    data = body.model_dump(exclude_unset=True)
    _check(db, user, _COURSE_REFS, data)
    if "title" in data and not data["title"]:
        raise OrbitError("validation", status=422)
    if "outline" in data:
        data["outline"] = body.model_dump(mode="json", include={"outline"})["outline"]
    for k, v in data.items():
        setattr(row, k, v)
    db.commit()
    return service.courses_out(db, user, [row])[0]


@router.put("/courses/{course_id}/components")
def replace_components(course_id: uuid.UUID, body: list[ComponentIn], user: Me, db: Db) -> CourseOut:
    """Save the whole grading scheme. Existing parts keep their id, so graded work stays attached."""
    course = owned(db, Course, course_id, user.id)
    current = {c.id: c for c in course.components}
    kept: list[GradeComponent] = []
    for i, item in enumerate(body):
        row = current.get(item.id) if item.id else None
        if row is None:
            row = GradeComponent(user_id=user.id)
        for k, v in item.model_dump(exclude={"id"}).items():
            setattr(row, k, v)
        row.position = float(i)
        kept.append(row)
    course.components = kept
    db.commit()
    return service.courses_out(db, user, [course])[0]


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: uuid.UUID, user: Me, db: Db) -> None:
    """Moves the course with its tasks and classes to the trash as one unit."""
    course = owned(db, Course, course_id, user.id)
    now = clock.now()
    tasks = db.scalars(live(Task, user.id).where(Task.course_id == course.id)).all()
    work.delete_tasks(db, user, tasks)
    for t in tasks:
        t.deleted_at = now
    for e in db.scalars(live(Event, user.id).where(Event.course_id == course.id)):
        e.deleted_at = now
    course.deleted_at = now
    db.commit()


@router.post("/courses/{course_id}/restore")
def restore_course(course_id: uuid.UUID, user: Me, db: Db) -> CourseOut:
    course = owned(db, Course, course_id, user.id, deleted=True)
    stamp = course.deleted_at
    if stamp is not None:
        for model in (Task, Event):
            for row in db.scalars(select(model).where(model.course_id == course.id, model.deleted_at == stamp)):
                row.deleted_at = None
    course.deleted_at = None
    db.commit()
    return service.courses_out(db, user, [course])[0]


# --- materials -------------------------------------------------------------------------------------


@router.get("/materials")
def list_materials(
    user: Me,
    db: Db,
    course_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
) -> list[MaterialOut]:
    stmt = select(Material).where(Material.user_id == user.id)
    for column, value in (
        (Material.course_id, course_id),
        (Material.project_id, project_id),
        (Material.task_id, task_id),
    ):
        if value:
            stmt = stmt.where(column == value)
    rows = db.scalars(stmt.order_by(Material.position, Material.created_at))
    return [MaterialOut.model_validate(m) for m in rows]


@router.post("/materials", status_code=201)
def create_material(body: MaterialIn, user: Me, db: Db) -> MaterialOut:
    data = body.model_dump()
    _check(db, user, _MATERIAL_REFS, data)
    if data["url"] and not data["url"].lower().startswith(("http://", "https://", "mailto:")):
        data["url"] = "https://" + data["url"].lstrip("/")
    row = Material(user_id=user.id, position=work.next_position(db, user, Material), **data)
    db.add(row)
    db.commit()
    return MaterialOut.model_validate(row)


@router.patch("/materials/{material_id}")
def update_material(material_id: uuid.UUID, body: MaterialPatch, user: Me, db: Db) -> MaterialOut:
    row = owned(db, Material, material_id, user.id)
    data = body.model_dump(exclude_unset=True)
    if data.get("url") and not data["url"].lower().startswith(("http://", "https://", "mailto:")):
        data["url"] = "https://" + data["url"].lstrip("/")
    for k, v in data.items():
        setattr(row, k, v)
    db.commit()
    return MaterialOut.model_validate(row)


@router.delete("/materials/{material_id}", status_code=204)
def delete_material(material_id: uuid.UUID, user: Me, db: Db) -> None:
    db.delete(owned(db, Material, material_id, user.id))
    db.commit()
