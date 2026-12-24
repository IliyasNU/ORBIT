from __future__ import annotations

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from orbit.core.deps import Db, Me

from . import service

router = APIRouter(prefix="/api/search", tags=["search"])

Matches = Annotated[
    list[tuple[int, int]],
    Field(description="[start, end) of matched words, usable with JavaScript's `slice`"),
]


class SearchSnippet(BaseModel):
    text: str
    matches: Matches


class SearchHit(BaseModel):
    type: service.SearchType
    id: uuid.UUID
    kind: str = Field(description="Finer type: kind of a task, page, project, event or material")
    title: str
    title_matches: Matches
    subtitle: str = Field(description="What the item belongs to: course, project, parent page")
    snippet: SearchSnippet | None = Field(
        description="Text around the match when the title does not explain it"
    )
    icon: str
    color: str | None
    link: str
    date: dt.date | None = Field(description="Deadline of a task, next occurrence of an event")
    done: bool = Field(description="Finished, archived or paused; such items come later")


@router.get("")
def search_everything(
    user: Me,
    db: Db,
    q: Annotated[str, Query(max_length=300)] = "",
    types: Annotated[list[service.SearchType] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[SearchHit]:
    """Search the whole workspace by words, their beginnings and codes; small typos are forgiven."""
    hits, query = service.search(db, user, q, types, limit)
    terms = query.terms if query else ()
    return [
        SearchHit(
            type=hit.type,
            id=hit.id,
            kind=hit.kind,
            title=hit.title,
            title_matches=service.matches(hit.title, terms),
            subtitle=hit.subtitle,
            snippet=SearchSnippet(text=hit.snippet, matches=service.matches(hit.snippet, terms))
            if hit.snippet
            else None,
            icon=hit.icon,
            color=hit.color,
            link=hit.link,
            date=hit.date,
            done=hit.done,
        )
        for hit in hits
    ]
