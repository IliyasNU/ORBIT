from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Currency = Annotated[str, StringConstraints(to_upper=True, min_length=3, max_length=3)]


class WishFields(BaseModel):
    note: str = Field("", max_length=5000)
    url: str = Field("", max_length=2000)
    price: float | None = Field(None, ge=0, le=1e11)
    need: int = Field(1, ge=1, le=3)
    needed_by: date | None = None
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    material_id: uuid.UUID | None = None


class WishIn(WishFields):
    title: Title
    currency: Currency | None = None


class WishPatch(WishFields):
    title: Title = ""
    currency: Currency = "KZT"
    cool_off_until: date | None = None


class Advice(BaseModel):
    """Why an item is, or is not yet, a good purchase. Codes are translated by the interface."""

    verdict: Literal["buy", "wait", "consider", "none"]
    reasons: list[dict[str, Any]]


class WishOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    note: str
    url: str
    price: float | None
    currency: str
    need: int
    status: Literal["considering", "bought", "dropped"]
    needed_by: date | None
    cool_off_until: date | None
    bought_on: date | None
    paid: float | None
    course_id: uuid.UUID | None
    project_id: uuid.UUID | None
    goal_id: uuid.UUID | None
    material_id: uuid.UUID | None
    advice: Advice


class BuyIn(BaseModel):
    paid: float | None = Field(None, ge=0)
    day: date | None = None


class NeedOut(BaseModel):
    """Something the workspace itself says is needed, e.g. a required textbook."""

    material_id: uuid.UUID
    course_id: uuid.UUID | None
    title: str
    needed_by: date | None


class BudgetOut(BaseModel):
    currency: str
    monthly: float
    spent: float
    left: float | None


class WishlistOut(BaseModel):
    items: list[WishOut]
    budget: BudgetOut
    needs: list[NeedOut]
