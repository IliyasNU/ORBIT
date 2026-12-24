from __future__ import annotations

import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from orbit.core import clock
from orbit.core.db import check_ref, live, owned
from orbit.core.deps import Db, Me, Turn
from orbit.core.errors import OrbitError
from orbit.modules.areas.models import Area
from orbit.modules.planner.models import PlanBlock
from orbit.modules.planner.service import set_habit_log
from orbit.modules.study.models import Course
from orbit.modules.work.models import Project, Task
from orbit.modules.work.service import next_position

from . import service
from .models import Goal, Habit
from .schemas import GoalIn, GoalOut, GoalPatch, HabitIn, HabitLogIn, HabitOut, HabitPatch, LinkIn

router = APIRouter(prefix="/api", tags=["rhythm"])
_LINKS = {"project": Project, "roadmap": Project, "course": Course, "habit": Habit, "task": Task}


@router.get("/goals")
def list_goals(user: Me, db: Db) -> list[GoalOut]:
    return service.goals_out(db, user, db.scalars(live(Goal, user.id).order_by(Goal.position, Goal.created_at)).all())


@router.post("/goals", status_code=201)
def create_goal(body: GoalIn, user: Me, db: Db) -> GoalOut:
    check_ref(db, Area, body.area_id, user.id)
    row = Goal(user_id=user.id, position=next_position(db, user, Goal), **body.model_dump())
    db.add(row)
    db.commit()
    return service.goals_out(db, user, [row])[0]


@router.patch("/goals/{goal_id}")
def update_goal(goal_id: uuid.UUID, body: GoalPatch, user: Me, db: Db) -> GoalOut:
    row = owned(db, Goal, goal_id, user.id)
    data = body.model_dump(exclude_unset=True)
    check_ref(db, Area, data.get("area_id"), user.id)
    if "title" in data and not data["title"]:
        raise OrbitError("validation", status=422)
    for k, v in data.items():
        setattr(row, k, v)
    db.commit()
    return service.goals_out(db, user, [row])[0]


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: uuid.UUID, user: Me, db: Db) -> None:
    owned(db, Goal, goal_id, user.id).deleted_at = clock.now()
    db.commit()


@router.post("/goals/{goal_id}/restore")
def restore_goal(goal_id: uuid.UUID, user: Me, db: Db) -> GoalOut:
    row = owned(db, Goal, goal_id, user.id, deleted=True)
    row.deleted_at = None
    db.commit()
    return service.goals_out(db, user, [row])[0]


@router.post("/goals/{goal_id}/links")
def link_to_goal(goal_id: uuid.UUID, body: LinkIn, user: Me, db: Db) -> GoalOut:
    goal = owned(db, Goal, goal_id, user.id)
    owned(db, _LINKS[body.type], body.id, user.id).goal_id = goal.id
    db.commit()
    return service.goals_out(db, user, [goal])[0]


@router.post("/goals/{goal_id}/unlink")
def unlink_from_goal(goal_id: uuid.UUID, body: LinkIn, user: Me, db: Db) -> GoalOut:
    goal = owned(db, Goal, goal_id, user.id)
    row = owned(db, _LINKS[body.type], body.id, user.id)
    if row.goal_id == goal.id:
        row.goal_id = None
    db.commit()
    return service.goals_out(db, user, [goal])[0]


@router.get("/habits")
def list_habits(user: Me, db: Db) -> list[HabitOut]:
    rows = db.scalars(live(Habit, user.id).order_by(Habit.paused, Habit.position, Habit.created_at)).all()
    return service.habits_out(db, user, rows)


@router.post("/habits", status_code=201)
def create_habit(body: HabitIn, user: Me, db: Db) -> HabitOut:
    check_ref(db, Area, body.area_id, user.id)
    check_ref(db, Goal, body.goal_id, user.id)
    data = body.model_dump()
    if data["weekdays"]:
        data["per_week"] = len(data["weekdays"])
    row = Habit(user_id=user.id, position=next_position(db, user, Habit), **data)
    db.add(row)
    db.commit()
    return service.habits_out(db, user, [row])[0]


@router.patch("/habits/{habit_id}")
def update_habit(habit_id: uuid.UUID, body: HabitPatch, user: Me, db: Db) -> HabitOut:
    row = owned(db, Habit, habit_id, user.id)
    data = body.model_dump(exclude_unset=True)
    check_ref(db, Area, data.get("area_id"), user.id)
    check_ref(db, Goal, data.get("goal_id"), user.id)
    if "title" in data and not data["title"]:
        raise OrbitError("validation", status=422)
    if data.get("weekdays"):
        data["per_week"] = len(data["weekdays"])
    for k, v in data.items():
        setattr(row, k, v)
    if row.paused or not row.in_plan:
        _release(db, row)
    db.commit()
    return service.habits_out(db, user, [row])[0]


def _release(db: Db, habit: Habit) -> None:
    for b in db.scalars(
        select(PlanBlock).where(
            PlanBlock.habit_id == habit.id, PlanBlock.status == "planned", PlanBlock.start_at > clock.now()
        )
    ):
        db.delete(b)


@router.put("/habits/{habit_id}/log")
def log_habit(habit_id: uuid.UUID, body: HabitLogIn, user: Turn, db: Db) -> HabitOut:
    habit = owned(db, Habit, habit_id, user.id)
    set_habit_log(db, user, habit.id, body.day, body.status)
    # Ticking the habit also confirms the calendar block of that day, and the other way round.
    block = db.scalar(
        select(PlanBlock).where(
            PlanBlock.habit_id == habit.id,
            PlanBlock.status.in_(("planned", "done")),
            func.date(func.timezone(service.user_prefs(user).timezone, PlanBlock.start_at)) == body.day,
        )
    )
    if block:
        block.status = "done" if body.status == "done" else "planned"
    db.commit()
    return service.habits_out(db, user, [habit])[0]


@router.delete("/habits/{habit_id}", status_code=204)
def delete_habit(habit_id: uuid.UUID, user: Me, db: Db) -> None:
    habit = owned(db, Habit, habit_id, user.id)
    _release(db, habit)
    habit.deleted_at = clock.now()
    db.commit()


@router.post("/habits/{habit_id}/restore")
def restore_habit(habit_id: uuid.UUID, user: Me, db: Db) -> HabitOut:
    row = owned(db, Habit, habit_id, user.id, deleted=True)
    row.deleted_at = None
    db.commit()
    return service.habits_out(db, user, [row])[0]
