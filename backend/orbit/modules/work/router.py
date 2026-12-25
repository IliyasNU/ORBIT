from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import or_, select

from orbit.core import clock
from orbit.core.db import check_ref, live, owned
from orbit.core.deps import Db, Me, Turn
from orbit.core.errors import NotFound, OrbitError
from orbit.modules.pages.models import Page

from . import service
from .models import Milestone, Project, Task
from .schemas import (
    BulkIds,
    BulkPatch,
    CompletionOut,
    DeletedOut,
    FinishIn,
    MilestoneIn,
    MilestoneOut,
    MilestonePatch,
    ProjectCreate,
    ProjectDetail,
    ProjectOut,
    ProjectPatch,
    ReopenIn,
    ReorderIn,
    RestoreIn,
    TaskCreate,
    TaskOut,
    TaskPatch,
)

router = APIRouter(prefix="/api", tags=["work"])


@router.get("/tasks")
def list_tasks(
    user: Me,
    db: Db,
    status: Literal["open", "done", "all"] = "open",
    course_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    parent_id: uuid.UUID | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    limit: int = Query(2000, ge=1, le=5000),
    offset: int = Query(0, ge=0),
) -> list[TaskOut]:
    stmt = live(Task, user.id)
    if status == "open":
        stmt = stmt.where(Task.status.in_(service.OPEN)).order_by(Task.position, Task.created_at)
    elif status == "done":
        stmt = stmt.where(Task.status == "done").order_by(Task.completed_at.desc())
    else:
        stmt = stmt.order_by(Task.position, Task.created_at)
    for column, value in ((Task.course_id, course_id), (Task.project_id, project_id), (Task.parent_id, parent_id)):
        if value is not None:
            stmt = stmt.where(column == value)
    if due_from:
        stmt = stmt.where(Task.due_date >= due_from)
    if due_to:
        stmt = stmt.where(Task.due_date <= due_to)
    return service.tasks_out(db, user, db.scalars(stmt.limit(limit).offset(offset)).all())


@router.post("/tasks", status_code=201)
def create_task(body: TaskCreate, user: Me, db: Db) -> TaskOut:
    data = body.model_dump()
    if "auto_plan" not in body.model_fields_set:
        data.pop("auto_plan")
        data["auto_plan"] = body.parent_id is None
    task = service.create_task(db, user, data)
    db.commit()
    return service.task_out(db, user, task)


@router.patch("/tasks/bulk")
def bulk_update_tasks(body: BulkPatch, user: Turn, db: Db) -> list[TaskOut]:
    rows = db.scalars(live(Task, user.id).where(Task.id.in_(body.ids))).all()
    for t in rows:
        service.update_task(db, user, t, body.patch.model_dump(exclude_unset=True))
    db.commit()
    return service.tasks_out(db, user, rows)


@router.post("/tasks/bulk-delete")
def bulk_delete_tasks(body: BulkIds, user: Me, db: Db) -> DeletedOut:
    out = service.delete_tasks(db, user, db.scalars(live(Task, user.id).where(Task.id.in_(body.ids))).all())
    db.commit()
    return out


@router.post("/tasks/restore")
def restore_tasks(body: RestoreIn, user: Me, db: Db) -> list[TaskOut]:
    rows = service.restore_tasks(db, user, body.ids, body.blocks)
    db.commit()
    return service.tasks_out(db, user, rows)


@router.get("/tasks/{task_id}")
def get_task(task_id: uuid.UUID, user: Me, db: Db) -> TaskOut:
    return service.task_out(db, user, owned(db, Task, task_id, user.id))


@router.patch("/tasks/{task_id}")
def update_task(task_id: uuid.UUID, body: TaskPatch, user: Turn, db: Db) -> TaskOut:
    task = owned(db, Task, task_id, user.id)
    service.update_task(db, user, task, body.model_dump(exclude_unset=True))
    db.commit()
    return service.task_out(db, user, task)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: uuid.UUID, user: Me, db: Db) -> DeletedOut:
    out = service.delete_tasks(db, user, [owned(db, Task, task_id, user.id)])
    db.commit()
    return out


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: uuid.UUID, user: Turn, db: Db, body: FinishIn = FinishIn()) -> CompletionOut:
    """Finish a task, or let it go. The answer says what has changed besides, and `undo` takes it back through `reopen`."""
    out = service.complete(db, user, owned(db, Task, task_id, user.id), body.status, body.repeat)
    db.commit()
    return out


@router.post("/tasks/{task_id}/reopen")
def reopen_task(task_id: uuid.UUID, body: ReopenIn, user: Turn, db: Db) -> TaskOut:
    task = service.reopen(db, user, owned(db, Task, task_id, user.id), body)
    db.commit()
    return service.task_out(db, user, task)


@router.post("/tasks/reorder")
def reorder_task(body: ReorderIn, user: Turn, db: Db) -> TaskOut:
    task = owned(db, Task, body.id, user.id)
    service.place_between(db, user, Task, task, body.after, body.before)
    patch: dict = {}
    if body.column_id:
        patch["column_id"] = body.column_id
    if body.set_milestone:
        patch["milestone_id"] = body.milestone_id
    if patch:
        service.update_task(db, user, task, patch)
    db.commit()
    return service.task_out(db, user, task)


# --- projects and roadmaps -------------------------------------------------------------------------


@router.get("/projects")
def list_projects(user: Me, db: Db, kind: Literal["project", "roadmap"] | None = None) -> list[ProjectOut]:
    stmt = live(Project, user.id).order_by(Project.position, Project.created_at)
    if kind:
        stmt = stmt.where(Project.kind == kind)
    return service.projects_out(db, user, db.scalars(stmt).all())


@router.post("/projects", status_code=201)
def create_project(body: ProjectCreate, user: Me, db: Db) -> ProjectOut:
    project = service.create_project(db, user, body.model_dump())
    db.commit()
    return service.projects_out(db, user, [project])[0]


@router.get("/projects/{project_id}")
def get_project(project_id: uuid.UUID, user: Me, db: Db) -> ProjectDetail:
    project = owned(db, Project, project_id, user.id)
    milestones = db.scalars(
        select(Milestone).where(Milestone.project_id == project.id).order_by(Milestone.position, Milestone.created_at)
    ).all()
    tasks = db.scalars(
        live(Task, user.id).where(Task.project_id == project.id).order_by(Task.position, Task.created_at)
    ).all()
    return ProjectDetail(
        project=service.projects_out(db, user, [project])[0],
        milestones=[MilestoneOut.model_validate(m) for m in milestones],
        tasks=service.tasks_out(db, user, tasks),
    )


@router.patch("/projects/{project_id}")
def update_project(project_id: uuid.UUID, body: ProjectPatch, user: Me, db: Db) -> ProjectOut:
    project = owned(db, Project, project_id, user.id)
    data = body.model_dump(exclude_unset=True)
    for key, model in (*[(k, service._REFS[k]) for k in ("area_id", "goal_id", "course_id")], ("page_id", Page)):
        if data.get(key):
            check_ref(db, model, data[key], user.id)
    columns = data.pop("columns", None)
    if "title" in data and not data["title"]:
        raise OrbitError("validation", status=422)
    for k, v in data.items():
        setattr(project, k, v)
    if columns is not None:
        service.update_columns(db, project, columns)
    db.commit()
    return service.projects_out(db, user, [project])[0]


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: uuid.UUID, user: Me, db: Db) -> None:
    """The project and its tasks go to the trash together and can be restored together."""
    project = owned(db, Project, project_id, user.id)
    now = clock.now()
    tasks = db.scalars(live(Task, user.id).where(Task.project_id == project.id)).all()
    service.delete_tasks(db, user, tasks)
    for t in tasks:
        t.deleted_at = now
    project.deleted_at = now
    db.commit()


@router.post("/projects/{project_id}/restore")
def restore_project(project_id: uuid.UUID, user: Me, db: Db) -> ProjectOut:
    project = owned(db, Project, project_id, user.id, deleted=True)
    stamp = project.deleted_at
    if stamp is not None:
        for t in db.scalars(select(Task).where(Task.project_id == project.id, Task.deleted_at == stamp)):
            t.deleted_at = None
    project.deleted_at = None
    db.commit()
    return service.projects_out(db, user, [project])[0]


@router.post("/projects/{project_id}/milestones", status_code=201)
def create_milestone(project_id: uuid.UUID, body: MilestoneIn, user: Me, db: Db) -> MilestoneOut:
    project = owned(db, Project, project_id, user.id)
    data = body.model_dump()
    if data["position"] is None:
        data["position"] = service.next_position(db, user, Milestone, project_id=project.id)
    row = Milestone(user_id=user.id, project_id=project.id, **data)
    db.add(row)
    db.commit()
    return MilestoneOut.model_validate(row)


@router.patch("/milestones/{milestone_id}")
def update_milestone(milestone_id: uuid.UUID, body: MilestonePatch, user: Me, db: Db) -> MilestoneOut:
    row = owned(db, Milestone, milestone_id, user.id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    db.commit()
    return MilestoneOut.model_validate(row)


@router.delete("/milestones/{milestone_id}", status_code=204)
def delete_milestone(milestone_id: uuid.UUID, user: Me, db: Db) -> None:
    """Tasks stay in the project, they just lose the milestone."""
    db.delete(owned(db, Milestone, milestone_id, user.id))
    db.commit()


@router.get("/tags")
def list_tags(user: Me, db: Db) -> list[str]:
    rows = db.scalars(live(Task, user.id).with_only_columns(Task.tags).where(or_(Task.tags != []))).all()
    counts: dict[str, int] = {}
    for tags in rows:
        for t in tags:
            counts[t] = counts.get(t, 0) + 1
    return sorted(counts, key=lambda t: (-counts[t], t))


@router.post("/projects/reorder")
def reorder_project(body: ReorderIn, user: Me, db: Db) -> list[ProjectOut]:
    row = db.get(Project, body.id)
    if row is None or row.user_id != user.id:
        raise NotFound("projects")
    service.place_between(db, user, Project, row, body.after, body.before)
    db.commit()
    return list_projects(user, db)
