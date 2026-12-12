"""Plain-code evidence for a listing. Every agent reads from this, so the team and the baseline see the same facts.

Claim kinds map to tools. A kind with no tool (e.g. 'renovated') can only end as can't tell.
"""
from __future__ import annotations

from functools import lru_cache

from . import tools
from .schemas import Listing, ToolResult, found, missing

KIND_TOOLS = {
    "station_walk": ["walk_time_station"],
    "supermarket_walk": ["walk_time_supermarket"],
    "gym_walk": ["walk_time_gym"],
    "quiet": ["late_night", "nearby_das"],
    "trees_leafy": ["trees"],
    "nightlife_or_cafes": ["late_night", "walk_time_venue"],
    "building_work": ["nearby_das"],
    "parking": ["listing_parking"],
    "other": [],
}
KINDS = list(KIND_TOOLS)


def _listing_parking(l: Listing) -> ToolResult:
    return found({"parking_spaces": l.parking}, "The listing's own details (Domain)") \
        if l.parking is not None else missing("The listing doesn't say", "The listing")


def gather(l: Listing) -> dict[str, dict]:
    """Every tool result for the listing, as plain dicts (ok, value, source, as_of, reason)."""
    return _gather(l.model_dump_json())


@lru_cache(maxsize=64)
def _gather(listing_json: str) -> dict[str, dict]:
    l = Listing.model_validate_json(listing_json)
    out = {
        "walk_time_station": tools.walk_time(l.lat, l.lng, "station"),
        "walk_time_supermarket": tools.walk_time(l.lat, l.lng, "supermarket"),
        "walk_time_gym": tools.walk_time(l.lat, l.lng, "gym"),
        "walk_time_venue": tools.walk_time(l.lat, l.lng, "venue"),
        "late_night": tools.late_night(l.lat, l.lng),
        "trees": tools.trees(l.lat, l.lng),
        "nearby_das": tools.nearby_das(l.lat, l.lng),
        "listing_parking": _listing_parking(l),
    }
    return {k: v.model_dump() for k, v in out.items()}


def for_kind(evidence: dict[str, dict], kind: str) -> dict[str, dict]:
    return {name: evidence[name] for name in KIND_TOOLS.get(kind, [])}
