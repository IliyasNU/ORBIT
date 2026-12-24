from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter

from orbit.core import clock
from orbit.core.db import check_ref, owned
from orbit.core.deps import Db, Me
from orbit.core.errors import OrbitError
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.rhythm.models import Goal
from orbit.modules.study.models import Course, Material
from orbit.modules.work.models import Project

from . import service
from .models import WishItem
from .schemas import BuyIn, WishIn, WishlistOut, WishPatch

router = APIRouter(prefix="/api/wishlist", tags=["wishlist"])
_REFS = {"course_id": Course, "project_id": Project, "goal_id": Goal, "material_id": Material}


def _clean(db: Db, user: Me, data: dict) -> dict:
    for key, model in _REFS.items():
        if data.get(key):
            check_ref(db, model, data[key], user.id)
    if data.get("url") and not data["url"].lower().startswith(("http://", "https://")):
        data["url"] = "https://" + data["url"].lstrip("/")
    return data


@router.get("")
def get_wishlist(user: Me, db: Db) -> WishlistOut:
    return service.overview(db, user)


@router.post("", status_code=201)
def add_wish(body: WishIn, user: Me, db: Db) -> WishlistOut:
    prefs = user_prefs(user)
    data = _clean(db, user, body.model_dump())
    data["currency"] = data["currency"] or prefs.budget.currency
    # Wishes rest for a while by default; real needs do not have to wait.
    rest = prefs.budget.cool_off_days if body.need < 3 else 0
    until = clock.today(prefs.timezone) + timedelta(days=rest) if rest else None
    db.add(WishItem(user_id=user.id, cool_off_until=until, **data))
    db.commit()
    return service.overview(db, user)


@router.patch("/{item_id}")
def update_wish(item_id: uuid.UUID, body: WishPatch, user: Me, db: Db) -> WishlistOut:
    row = owned(db, WishItem, item_id, user.id)
    data = _clean(db, user, body.model_dump(exclude_unset=True))
    if "title" in data and not data["title"]:
        raise OrbitError("validation", status=422)
    for k, v in data.items():
        setattr(row, k, v)
    db.commit()
    return service.overview(db, user)


@router.post("/{item_id}/buy")
def buy_wish(item_id: uuid.UUID, body: BuyIn, user: Me, db: Db) -> WishlistOut:
    row = owned(db, WishItem, item_id, user.id)
    row.status = "bought"
    row.bought_on = body.day or clock.today(user_prefs(user).timezone)
    row.paid = body.paid if body.paid is not None else row.price  # type: ignore[assignment]
    if row.material_id and (m := db.get(Material, row.material_id)):
        m.done = True
    db.commit()
    return service.overview(db, user)


@router.post("/{item_id}/drop")
def drop_wish(item_id: uuid.UUID, user: Me, db: Db) -> WishlistOut:
    owned(db, WishItem, item_id, user.id).status = "dropped"
    db.commit()
    return service.overview(db, user)


@router.post("/{item_id}/reconsider")
def reconsider_wish(item_id: uuid.UUID, user: Me, db: Db) -> WishlistOut:
    row = owned(db, WishItem, item_id, user.id)
    if row.status == "bought" and row.material_id and (m := db.get(Material, row.material_id)):
        m.done = False  # the book is still needed
    row.status, row.bought_on, row.paid = "considering", None, None
    db.commit()
    return service.overview(db, user)


@router.delete("/{item_id}")
def delete_wish(item_id: uuid.UUID, user: Me, db: Db) -> WishlistOut:
    owned(db, WishItem, item_id, user.id).deleted_at = clock.now()
    db.commit()
    return service.overview(db, user)
