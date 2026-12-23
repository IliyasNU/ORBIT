from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.study.models import Course, Material, Term

from .models import WishItem
from .schemas import Advice, BudgetOut, NeedOut, WishlistOut, WishOut


def overview(db: Session, user: User) -> WishlistOut:
    prefs = user_prefs(user)
    today = clock.today(prefs.timezone)
    items = db.scalars(live(WishItem, user.id).order_by(WishItem.status, WishItem.need.desc(), WishItem.created_at)).all()
    month = today.replace(day=1)
    spent = sum(
        float(i.paid if i.paid is not None else i.price or 0)
        for i in items
        if i.status == "bought" and i.bought_on and i.bought_on >= month and i.currency == prefs.budget.currency
    )
    left = prefs.budget.monthly - spent if prefs.budget.monthly else None
    budget = BudgetOut(currency=prefs.budget.currency, monthly=prefs.budget.monthly, spent=spent, left=left)
    courses = {c.id: c for c in db.scalars(live(Course, user.id))}
    out = [item_out(i, today, budget, courses, suggest=prefs.budget.suggestions) for i in items]
    order = {"buy": 0, "consider": 1, "wait": 2, "none": 3}
    out.sort(key=lambda i: (i.status != "considering", order[i.advice.verdict], -i.need))
    return WishlistOut(items=out, budget=budget, needs=_needs(db, user, items, courses) if prefs.budget.suggestions else [])


def item_out(i: WishItem, today: date, budget: BudgetOut, courses: dict, *, suggest: bool = True) -> WishOut:
    row = {c.key: getattr(i, c.key) for c in WishItem.__table__.columns}
    return WishOut.model_validate({**row, "advice": advise(i, today, budget, courses) if suggest else Advice(verdict="none", reasons=[])})


def advise(i: WishItem, today: date, budget: BudgetOut, courses: dict) -> Advice:
    """Transparent rules: need, timing, cooling-off period and budget. Never pushes a purchase."""
    if i.status != "considering":
        return Advice(verdict="none", reasons=[])
    reasons: list[dict] = []
    soon = i.needed_by is not None and i.needed_by <= today + timedelta(days=21)
    active = i.course_id in courses and not courses[i.course_id].archived
    if active:
        reasons.append({"code": "for_course", "title": courses[i.course_id].title})
    if i.needed_by:
        reasons.append({"code": "needed_by", "date": i.needed_by.isoformat()})
    necessary = i.need == 3 or soon

    affordable: bool | None = None
    if i.price is not None and budget.left is not None and i.currency == budget.currency:
        price = float(i.price)
        affordable = price <= budget.left
        if affordable:
            reasons.append({"code": "fits_budget", "left": round(budget.left - price, 2)})
        elif budget.monthly > 0:
            months = max(1, -(-int(price - budget.left) // max(1, int(budget.monthly))))
            reasons.append({"code": "over_budget", "months": months})
    elif i.price is None:
        reasons.append({"code": "no_price"})

    cooling = i.cool_off_until is not None and i.cool_off_until > today and not necessary
    if cooling:
        reasons.append({"code": "cooling_off", "date": i.cool_off_until.isoformat()})  # type: ignore[union-attr]
        return Advice(verdict="wait", reasons=reasons)
    if affordable is False:
        return Advice(verdict="consider" if necessary else "wait", reasons=reasons)
    if necessary:
        return Advice(verdict="buy", reasons=reasons)
    if i.cool_off_until is not None:
        reasons.append({"code": "still_wanted"})
    return Advice(verdict="consider", reasons=reasons)


def _needs(db: Session, user: User, items: list[WishItem], courses: dict) -> list[NeedOut]:
    """Required books of active courses that are neither in the list nor available as a file or link."""
    listed = {i.material_id for i in items if i.material_id}
    titles = {i.title.casefold() for i in items}
    terms = {t.id: t for t in db.scalars(select(Term).where(Term.user_id == user.id))}
    today = clock.today(user_prefs(user).timezone)
    out = []
    rows = db.scalars(
        select(Material).where(
            Material.user_id == user.id, Material.kind == "book", Material.required, Material.done.is_(False),
            Material.course_id.is_not(None), Material.file_id.is_(None), Material.url == "",
        )
    )  # fmt: skip
    for m in rows:
        course = courses.get(m.course_id)
        if course is None or course.archived or m.id in listed or m.title.casefold() in titles:
            continue
        term = terms.get(course.term_id)
        if term and term.end_date < today:
            continue
        needed = max(today, term.start_date) if term else None
        out.append(NeedOut(material_id=m.id, course_id=m.course_id, title=m.title, needed_by=needed))
    return out
