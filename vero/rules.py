"""The reviewer's rent rules as plain code (R2 to R4, R6), shared by labelling, the reviewer and scoring.

Thresholds are VERO's own (content/rules.js priceLevel): under 5 like-for-like ads, no verdict;
up to 3% above the middle is fair; "high" needs 8+ ads and more than 8% above; anything between is
"a bit high". "Low" is new for the hackathon: 8+ ads and more than 8% below.
"""
from __future__ import annotations

from .schemas import Listing
from .tools import find_comparables, rent_gap

VERDICTS = ["fair", "a_bit_high", "high", "low", "no_verdict"]
MIN_ADS, FIRM_ADS, FAIR_PCT, FIRM_PCT = 5, 8, 3.0, 8.0


def usable_comparables(listing: Listing) -> list[dict]:
    """R6: same type and bedrooms, listed in the 60 days before the snapshot, not furnished, not short stay."""
    r = find_comparables(listing)
    return [c for c in (r.value or []) if c["same_type_and_beds"] and not c["too_old"]
            and not c["furnished"] and not c["short_stay"]]


def rent_verdict(n: int, gap_pct: float | None) -> str:
    """The strongest verdict the rules allow for n like-for-like ads and this gap."""
    if n < MIN_ADS or gap_pct is None:
        return "no_verdict"                                   # R2
    if gap_pct <= FAIR_PCT:
        return "low" if gap_pct < -FIRM_PCT and n >= FIRM_ADS else "fair"
    if n < FIRM_ADS or gap_pct <= FIRM_PCT:
        return "a_bit_high"                                   # R3
    return "high"                                             # R4


def rent_facts(listing: Listing) -> dict:
    comps = usable_comparables(listing)
    g = rent_gap(listing.rent_weekly, [c["rent_weekly"] for c in comps])
    gap = g.value["gap_pct"] if g.ok else None
    return {"n": len(comps), "median": g.value["median"] if g.ok else None, "gap_pct": gap,
            "rules_allow": rent_verdict(len(comps), gap)}
