"""Shapes shared by the tools, agents, terminal app and web page."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

HomeType = Literal["unit", "house", "townhouse", "studio"]


class Comparable(BaseModel):
    """One similar ad, saved with the listing when it was collected."""
    address: str
    rent_weekly: int
    beds: int
    type: HomeType
    seen: str = Field(description="Date the ad was seen, YYYY-MM-DD")
    distance_m: int | None = None
    furnished: bool = False
    short_stay: bool = False
    notes: str = ""


class Listing(BaseModel):
    id: str
    address: str
    suburb: str
    postcode: str
    state: str = "NSW"
    type: HomeType
    beds: int
    baths: int | None = None
    parking: int | None = None
    rent_weekly: int
    seen: str = Field(description="Date the ad was seen, YYYY-MM-DD")
    ad_text: str
    lat: float | None = None
    lng: float | None = None
    comparables: list[Comparable] = []
    rewritten: bool = Field(False, description="True once ad_text is our own wording, safe to publish")


class ToolResult(BaseModel):
    """Every tool answers in this shape, so the reviewer can always check the source."""
    ok: bool
    value: Any = None
    source: str
    as_of: str | None = None
    reason: str | None = None   # why there is no value, when ok is False


def found(value: Any, source: str, as_of: str | None = None) -> ToolResult:
    return ToolResult(ok=True, value=value, source=source, as_of=as_of)


def missing(reason: str, source: str) -> ToolResult:
    return ToolResult(ok=False, source=source, reason=reason)
