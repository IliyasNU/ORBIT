"""Addresses inside the interface that notifications lead to."""

from __future__ import annotations

import uuid
from datetime import date

TODAY = "/"
REVIEW = "/review"


def task(task_id: uuid.UUID) -> str:
    return f"/tasks?task={task_id}"


def day(value: date) -> str:
    return f"/plan?date={value.isoformat()}"


def proposal(proposal_id: uuid.UUID) -> str:
    return f"/plan?proposal={proposal_id}"
