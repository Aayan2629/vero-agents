"""Council data: development applications nearby, late-night routes, street trees."""
from __future__ import annotations

from ..data import bundled
from ..schemas import ToolResult, found, missing
from .geo import metres

DA_SOURCE = "NSW Planning Portal Online DA data (open data)"
SIGNIFICANT = ("demolition", "residential flat", "shop top", "mixed use", "boarding", "seniors", "new multi")


def nearby_das(lat: float | None, lng: float | None, radius_m: int = 300) -> ToolResult:
    """Building work within 300 m that could change a rental. 'Determined' does not mean approved."""
    if lat is None or lng is None:
        return missing("The listing has no map position", DA_SOURCE)
    seed = bundled("da-waverley.json")
    rows = [dict(zip(["lat", "lng", "storeys", "dwellings", "status", "type", "lodged", "address", "kinds", "cost"], r))
            for r in seed["rows"]]
    lats = [r["lat"] for r in rows]
    lngs = [r["lng"] for r in rows]
    if not (min(lats) - 0.01 <= lat <= max(lats) + 0.01 and min(lngs) - 0.01 <= lng <= max(lngs) + 0.01):
        return missing("DA data is only bundled for Waverley Council so far", DA_SOURCE)
    near = []
    for r in rows:
        d = metres(lat, lng, r["lat"], r["lng"])
        status, kind = str(r["status"]).lower(), str(r["kinds"]).lower()
        if d > radius_m or any(w in status for w in ("withdrawn", "rejected", "refused")) or "modification" in str(r["type"]).lower():
            continue
        if r["storeys"] >= 3 or r["dwellings"] >= 2 or any(w in kind for w in SIGNIFICANT):
            near.append({**r, "distance_m": d})
    near.sort(key=lambda r: r["distance_m"])
    return found(near[:12], f"{DA_SOURCE}, {seed['council']}", seed["fetched"])


def late_night(lat: float | None, lng: float | None) -> ToolResult:
    return missing("Not built yet (Day 2): City of Sydney DCP late-night layer", "City of Sydney")


def trees(lat: float | None, lng: float | None) -> ToolResult:
    return missing("Not built yet (Day 2): council street tree data", "Council tree data")
