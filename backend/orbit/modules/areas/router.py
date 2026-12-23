from __future__ import annotations

import uuid

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from orbit.core.colors import Color
from orbit.core.db import owned
from orbit.core.deps import Db, Me

from .models import Area

router = APIRouter(prefix="/api/areas", tags=["areas"])


class AreaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    color: Color
    icon: str
    position: float


class AreaIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: Color = "slate"
    icon: str = Field("circle", max_length=40)


class AreaPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    color: Color | None = None
    icon: str | None = Field(None, max_length=40)
    position: float | None = None


@router.get("")
def list_areas(user: Me, db: Db) -> list[AreaOut]:
    rows = db.scalars(select(Area).where(Area.user_id == user.id).order_by(Area.position, Area.created_at))
    return [AreaOut.model_validate(a) for a in rows]


@router.post("", status_code=201)
def create_area(body: AreaIn, user: Me, db: Db) -> AreaOut:
    count = len(db.scalars(select(Area.id).where(Area.user_id == user.id)).all())
    row = Area(user_id=user.id, position=float(count), **body.model_dump())
    db.add(row)
    db.commit()
    return AreaOut.model_validate(row)


@router.patch("/{area_id}")
def patch_area(area_id: uuid.UUID, body: AreaPatch, user: Me, db: Db) -> AreaOut:
    row = owned(db, Area, area_id, user.id)
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(row, k, v)
    db.commit()
    return AreaOut.model_validate(row)


@router.delete("/{area_id}", status_code=204)
def delete_area(area_id: uuid.UUID, user: Me, db: Db) -> None:
    """Items keep existing; they simply stop belonging to an area."""
    db.delete(owned(db, Area, area_id, user.id))
    db.commit()
