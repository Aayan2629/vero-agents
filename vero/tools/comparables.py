"""Similar ads and the rent gap.

Similar ads are saved with each listing when it is collected (Listing.comparables), pulled from
Microburbs by `vero add` / `vero comps`, or typed in by hand outside Microburbs' area.

Ad age is counted back from the listing's date, or from the newest ad in the Microburbs snapshot when
that is older (the feed stops at its snapshot date, so counting from today would age every ad).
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
    ref = date.fromisoformat(listing.seen)
    if listing.comparables_as_of:
        ref = min(ref, date.fromisoformat(listing.comparables_as_of))
    rows = []
    for c in listing.comparables:
        age = (ref - date.fromisoformat(c.seen)).days if c.seen else None
        rows.append({**c.model_dump(), "age_days": age,
                     "same_type_and_beds": c.type == listing.type and c.beds == listing.beds,
                     # No date means we can't show it's recent, so it doesn't count (rule R6).
                     "too_old": age is None or age > MAX_AGE_DAYS})
    source = listing.comparables[0].source if listing.comparables else SOURCE
    return found(rows, source, ref.isoformat())


def rent_gap(asking: int, rents: list[int]) -> ToolResult:
    """How far the asking rent is from the middle of the chosen similar ads. Plain maths."""
    rents = [r for r in rents if r and r > 0]
    if not rents:
        return missing("No similar rents to compare with", "Calculated")
    mid = median(rents)
    return found({"asking": asking, "median": round(mid), "n": len(rents),
                  "gap_pct": round((asking - mid) / mid * 100, 1)}, "Calculated from the chosen similar ads")
