"""User preferences: one validated document. Every proactive behaviour has a switch here."""

from __future__ import annotations

from datetime import time
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from orbit.core.clock import is_timezone

Weekday = Literal["1", "2", "3", "4", "5", "6", "7"]  # ISO weekdays


class Window(BaseModel):
    start: time
    end: time

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("window must end after it starts")
        return self


def _default_windows() -> dict[str, list[Window]]:
    work = [Window(start=time(9), end=time(13)), Window(start=time(14), end=time(20))]
    weekend = [Window(start=time(11), end=time(17))]
    return {str(d): list(work) for d in range(1, 6)} | {"6": weekend, "7": []}


class Planning(BaseModel):
    windows: dict[Weekday, list[Window]] = Field(default_factory=_default_windows)
    wake: time = time(7, 30)
    sleep: time = time(23, 30)
    max_focus_min: int = Field(240, ge=30, le=720)
    block_min: int = Field(60, ge=20, le=180, description="Preferred length of a focus block")
    block_max: int = Field(90, ge=25, le=240)
    block_floor: int = Field(25, ge=10, le=90, description="Shortest useful block")
    buffer_min: int = Field(10, ge=0, le=60)
    peak: Literal["morning", "afternoon", "evening", "any"] = "morning"
    horizon_days: int = Field(14, ge=3, le=28)
    deadline_buffer_days: int = Field(1, ge=0, le=5)
    allow_stretch: bool = True
    # off: never suggest; suggest: quiet banner with a preview; auto: apply small repairs, always undoable
    autopilot: Literal["off", "suggest", "auto"] = "suggest"
    estimates: dict[str, int] = Field(
        default_factory=lambda: {
            "errand": 15,
            "task": 45,
            "assignment": 150,
            "lab": 150,
            "reading": 60,
            "quiz": 90,
            "exam": 480,
            "project": 480,
            "presentation": 180,
            "step": 90,
        }
    )

    @field_validator("windows")
    @classmethod
    def _sorted(cls, v: dict[str, list[Window]]):
        out: dict[str, list[Window]] = {}
        for day in map(str, range(1, 8)):
            merged: list[Window] = []
            for w in sorted(v.get(day, []), key=lambda w: w.start):
                if merged and w.start <= merged[-1].end:
                    merged[-1] = Window(start=merged[-1].start, end=max(merged[-1].end, w.end))
                else:
                    merged.append(w)
            out[day] = merged
        return out

    @model_validator(mode="after")
    def _blocks(self):
        self.block_max = max(self.block_max, self.block_min)
        self.block_floor = min(self.block_floor, self.block_min)
        return self


class Notifications(BaseModel):
    enabled: bool = True
    push: bool = False
    digest: bool = True
    digest_time: time = time(8, 30)
    events: bool = True
    event_lead_min: int = Field(10, ge=0, le=120)
    blocks: bool = False
    deadlines: bool = True
    deadline_days: int = Field(2, ge=1, le=14)
    weekly_review: bool = True
    quiet_start: time = time(22, 0)
    quiet_end: time = time(8, 0)
    daily_cap: int = Field(8, ge=1, le=50)


class Assistant(BaseModel):
    enabled: bool = True
    # "server": whatever the instance offers (may be nothing) — the assistant then works with built-in commands
    provider: Literal["server", "anthropic", "openai", "none"] = "server"
    model: str = Field("", max_length=120)
    base_url: str = Field("", max_length=300)
    # confirm: every change waits for approval; auto_safe: additive changes apply immediately (undoable)
    approvals: Literal["confirm", "auto_safe"] = "confirm"
    use_for_imports: bool = True


class Modules(BaseModel):
    study: bool = True
    projects: bool = True
    roadmaps: bool = True
    rhythm: bool = True
    insights: bool = True
    wishlist: bool = False


class Budget(BaseModel):
    currency: str = Field("KZT", min_length=3, max_length=3)
    monthly: float = Field(0, ge=0)
    cool_off_days: int = Field(7, ge=0, le=90)
    suggestions: bool = True


class Insights(BaseModel):
    recommendations: bool = True
    muted: list[str] = Field(default_factory=list, max_length=50)


class Preferences(BaseModel):
    locale: Literal["ru", "en"] = "ru"
    theme: Literal["system", "light", "dark"] = "system"
    timezone: str = "Asia/Almaty"
    week_start: Literal[1, 7] = 1
    planning: Planning = Field(default_factory=Planning)
    notifications: Notifications = Field(default_factory=Notifications)
    assistant: Assistant = Field(default_factory=Assistant)
    modules: Modules = Field(default_factory=Modules)
    budget: Budget = Field(default_factory=Budget)
    insights: Insights = Field(default_factory=Insights)
    onboarded: bool = False
    welcome_back: bool = True

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        if not is_timezone(v):
            raise ValueError("unknown timezone")
        return v


def deep_merge(base: dict, patch: dict) -> dict:
    """Recursive merge for partial preference updates. `windows` and `estimates` merge per key."""
    out = dict(base)
    for k, v in patch.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out
