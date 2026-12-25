from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from orbit.core import clock
from orbit.core.db import check_ref, owned
from orbit.core.deps import Db, Me, Turn
from orbit.core.errors import OrbitError
from orbit.modules.rhythm.models import Habit
from orbit.modules.work import service as work
from orbit.modules.work.models import Task

from . import service, today
from .models import PlanBlock, Proposal, TimeEntry
from .schemas import (
    BlockDone,
    BlockDoneOut,
    BlockIn,
    BlockOut,
    BlockPatch,
    BlockReopen,
    DraftBlockPatch,
    FocusOut,
    FocusStart,
    FocusStop,
    FocusStopped,
    ForecastOut,
    PlanStatus,
    ProposalOut,
    ProposeIn,
    ReturnOut,
    ReturnResolve,
    TimeEntryIn,
    TimeEntryOut,
    TodayOut,
)

router = APIRouter(prefix="/api", tags=["planner"])


@router.get("/today")
def get_today(user: Me, db: Db, day: date | None = None) -> TodayOut:
    return today.today_view(db, user, day)


# --- proposals -------------------------------------------------------------------------------------


@router.post("/plan/propose", status_code=201)
def propose_plan(body: ProposeIn, user: Me, db: Db) -> ProposalOut:
    p = service.propose(db, user, body)
    db.commit()
    return service.proposal_out(p)


@router.get("/plan/proposals/{proposal_id}")
def get_proposal(proposal_id: uuid.UUID, user: Me, db: Db) -> ProposalOut:
    return service.proposal_out(owned(db, Proposal, proposal_id, user.id))


@router.get("/plan/draft")
def get_draft(user: Me, db: Db) -> ProposalOut | None:
    """The proposal that is waiting for a decision, if it is still fresh."""
    p = db.scalar(
        select(Proposal)
        .where(
            Proposal.user_id == user.id, Proposal.status == "draft",
            Proposal.created_at > datetime.now(UTC) - timedelta(hours=12),
        )
        .order_by(Proposal.created_at.desc())
        .limit(1)
    )  # fmt: skip
    return service.proposal_out(p) if p else None


@router.patch("/plan/proposals/{proposal_id}/blocks/{key}")
def edit_proposed_block(proposal_id: uuid.UUID, key: str, body: DraftBlockPatch, user: Turn, db: Db) -> ProposalOut:
    p = service.edit_draft(db, user, owned(db, Proposal, proposal_id, user.id), key, body)
    db.commit()
    return service.proposal_out(p)


@router.post("/plan/proposals/{proposal_id}/apply")
def apply_proposal(proposal_id: uuid.UUID, user: Turn, db: Db) -> ProposalOut:
    p = service.apply(db, user, owned(db, Proposal, proposal_id, user.id))
    db.commit()
    return service.proposal_out(p)


@router.post("/plan/proposals/{proposal_id}/discard")
def discard_proposal(proposal_id: uuid.UUID, user: Me, db: Db) -> ProposalOut:
    p = owned(db, Proposal, proposal_id, user.id)
    if p.status == "draft":
        p.status = "discarded"
        p.decided_at = clock.now()
        db.commit()
    return service.proposal_out(p)


@router.post("/plan/proposals/{proposal_id}/undo")
def undo_proposal(proposal_id: uuid.UUID, user: Turn, db: Db) -> ProposalOut:
    p = service.undo(db, user, owned(db, Proposal, proposal_id, user.id))
    db.commit()
    return service.proposal_out(p)


@router.get("/plan/status")
def get_plan_status(user: Me, db: Db) -> PlanStatus:
    return service.plan_status(db, user)


@router.get("/plan/forecast")
def get_forecast(user: Me, db: Db, until: date | None = None) -> ForecastOut:
    return service.forecast(db, user, until)


# --- blocks ----------------------------------------------------------------------------------------


@router.get("/blocks")
def list_blocks(start: datetime, end: datetime, user: Me, db: Db) -> list[BlockOut]:
    if end <= start or end - start > timedelta(days=400):
        raise OrbitError("invalid_range", status=422)
    return service.blocks_out(db, user, service.blocks_between(db, user, start, end))


@router.get("/tasks/{task_id}/blocks")
def list_task_blocks(task_id: uuid.UUID, user: Me, db: Db) -> list[BlockOut]:
    check_ref(db, Task, task_id, user.id)
    rows = db.scalars(select(PlanBlock).where(PlanBlock.task_id == task_id).order_by(PlanBlock.start_at)).all()
    return service.blocks_out(db, user, rows)


@router.post("/blocks", status_code=201)
def create_block(body: BlockIn, user: Me, db: Db) -> BlockOut:
    """Blocks created by hand are pinned: the planner works around them."""
    check_ref(db, Task, body.task_id, user.id)
    check_ref(db, Habit, body.habit_id, user.id)
    row = PlanBlock(user_id=user.id, pinned=True, reasons=[{"code": "manual"}], **body.model_dump())
    db.add(row)
    db.commit()
    return service.blocks_out(db, user, [row])[0]


@router.patch("/blocks/{block_id}")
def update_block(block_id: uuid.UUID, body: BlockPatch, user: Me, db: Db) -> BlockOut:
    row = owned(db, PlanBlock, block_id, user.id)
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    start = data.get("start_at", row.start_at)
    end = data.get("end_at", start + (row.end_at - row.start_at))
    if end <= start:
        raise OrbitError("invalid_range", status=422)
    if start != row.start_at or end != row.end_at:
        row.pinned = True
        row.start_at, row.end_at = start, end
        if row.status in ("missed", "skipped") and end > clock.now():
            row.status = "planned"
    if "pinned" in data:
        row.pinned = data["pinned"]
    if "title" in data:
        row.title = data["title"]
    db.commit()
    return service.blocks_out(db, user, [row])[0]


@router.delete("/blocks/{block_id}", status_code=204)
def delete_block(block_id: uuid.UUID, user: Me, db: Db) -> None:
    db.delete(owned(db, PlanBlock, block_id, user.id))
    db.commit()


@router.post("/blocks/{block_id}/done")
def finish_block(block_id: uuid.UUID, body: BlockDone, user: Turn, db: Db) -> BlockDoneOut:
    out = service.complete_block(db, user, owned(db, PlanBlock, block_id, user.id), body.minutes, body.complete_task)
    db.commit()
    return out


@router.post("/blocks/{block_id}/skip")
def skip_block(block_id: uuid.UUID, user: Turn, db: Db) -> BlockOut:
    """ "Did not happen" is information, not a failure: the work simply returns to the pool."""
    row = owned(db, PlanBlock, block_id, user.id)
    if row.status == "done":
        service.reopen_block(db, user, row)
    row.status = "skipped"
    db.commit()
    return service.blocks_out(db, user, [row])[0]


@router.post("/blocks/{block_id}/reopen")
def reopen_block(block_id: uuid.UUID, user: Turn, db: Db, body: BlockReopen = BlockReopen()) -> BlockOut:
    row = service.reopen_block(db, user, owned(db, PlanBlock, block_id, user.id), body.undo)
    db.commit()
    return service.blocks_out(db, user, [row])[0]


# --- time ------------------------------------------------------------------------------------------


@router.get("/focus")
def get_focus(user: Me, db: Db) -> FocusOut:
    return service.focus_out(db, user)


@router.post("/focus/start")
def start_focus(body: FocusStart, user: Turn, db: Db) -> FocusOut:
    out = service.start_focus(db, user, body.task_id, body.block_id)
    db.commit()
    return out


@router.post("/focus/stop")
def stop_focus(body: FocusStop, user: Turn, db: Db) -> FocusStopped:
    out = service.stop_focus(db, user, body.minutes, body.complete_task)
    db.commit()
    return out


@router.get("/tasks/{task_id}/time")
def list_time_entries(task_id: uuid.UUID, user: Me, db: Db) -> list[TimeEntryOut]:
    return [TimeEntryOut.model_validate(e) for e in service.entries_for(db, user, task_id)]


@router.post("/time", status_code=201)
def add_time_entry(body: TimeEntryIn, user: Me, db: Db) -> TimeEntryOut:
    check_ref(db, Task, body.task_id, user.id)
    end = (body.started_at + timedelta(minutes=body.minutes)) if body.started_at else clock.now()
    entry = work.log_time(
        db, user, task_id=body.task_id, start=end - timedelta(minutes=body.minutes), end=end, source="manual"
    )
    db.commit()
    return TimeEntryOut.model_validate(entry)


@router.delete("/time/{entry_id}", status_code=204)
def delete_time_entry(entry_id: uuid.UUID, user: Me, db: Db) -> None:
    entry = owned(db, TimeEntry, entry_id, user.id)
    task_id = entry.task_id
    db.delete(entry)
    db.flush()
    if task_id:
        work.refresh_spent(db, task_id)
    db.commit()


# --- coming back -----------------------------------------------------------------------------------


@router.get("/return")
def get_return(user: Me, db: Db) -> ReturnOut:
    return today.return_view(db, user)


@router.post("/return/resolve")
def resolve_return(body: ReturnResolve, user: Turn, db: Db) -> ProposalOut:
    p = today.resolve_return(db, user, body)
    db.commit()
    return service.proposal_out(p)


@router.post("/return/dismiss", status_code=204)
def dismiss_return(user: Me, db: Db) -> None:
    user.away_since = None
    db.commit()
