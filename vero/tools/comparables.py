"""Similar ads and the rent gap.

Day 1: similar ads are the ones saved with each listing when it was collected (Listing.comparables).
Open question: whether to pull them live from Microburbs instead (needs Aayan's OK to use the key).
"""
from __future__ import annotations

from datetime import date
from statistics import median

from ..schemas import Comparable, Listing, ToolResult, found, missing

SOURCE = "Similar ads saved with the listing"
MAX_AGE_DAYS = 60   # rule R6. Agree on this before labelling.


def find_comparables(listing: Listing) -> ToolResult:
    """Every saved ad with the same type and bedrooms. The rent agent decides which ones really count."""
    if not listing.comparables:
        return missing("No similar ads saved for this listing yet", SOURCE)
    seen = date.fromisoformat(listing.seen)
    rows = []
    for c in listing.comparables:
        age = (seen - date.fromisoformat(c.seen)).days
        rows.append({**c.model_dump(), "age_days": age,
                     "same_type_and_beds": c.type == listing.type and c.beds == listing.beds,
                     "too_old": age > MAX_AGE_DAYS})
    return found(rows, SOURCE, listing.seen)


def rent_gap(asking: int, rents: list[int]) -> ToolResult:
    """How far the asking rent is from the middle of the chosen similar ads. Plain maths."""
    rents = [r for r in rents if r and r > 0]
    if not rents:
        return missing("No similar rents to compare with", "Calculated")
    mid = median(rents)
    return found({"asking": asking, "median": round(mid), "n": len(rents),
                  "gap_pct": round((asking - mid) / mid * 100, 1)}, "Calculated from the chosen similar ads")
