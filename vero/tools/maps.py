"""Walking time to the nearest station, supermarket, gym or venue.

Places: Overture Maps (bundled, Greater Sydney). Routes: OSRM foot routing on OpenStreetMap,
the same free service the extension uses. If routing fails we fall back to a labelled estimate.
"""
from __future__ import annotations

import httpx

from ..data import bundled
from ..schemas import ToolResult, found, missing
from .geo import cached, metres, walk_estimate_min

KINDS = {"station", "supermarket", "gym", "venue"}
PLACES_SOURCE = "Overture Maps places, release 2026-10-21"


STATIONS_SOURCE = "OpenStreetMap stations (ODbL), fetched 2026-12-12"


def nearest_places(lat: float, lng: float, kind: str, k: int = 3) -> list[dict]:
    if kind == "station":   # Overture's stations include closed and mislabelled ones, so use OpenStreetMap's list
        rows = [["station", f"{r[0]} ({r[1]})", "", r[2], r[3]] for r in bundled("stations-sydney.json")["rows"]]
    else:
        rows = [r for r in bundled("places-sydney.json")["rows"] if r[0] == kind]
    ranked = sorted(rows, key=lambda r: metres(lat, lng, r[3], r[4]))[:k]
    return [{"name": r[1], "lat": r[3], "lng": r[4], "straight_m": metres(lat, lng, r[3], r[4])} for r in ranked]


def _route(lat1, lng1, lat2, lng2) -> dict | None:
    def fetch():
        url = f"https://routing.openstreetmap.de/routed-foot/route/v1/foot/{lng1},{lat1};{lng2},{lat2}?overview=false"
        res = httpx.get(url, timeout=10)
        res.raise_for_status()
        r = (res.json().get("routes") or [None])[0]
        return {"metres": round(r["distance"]), "minutes": max(1, round(r["duration"] / 60))} if r else None

    key = ",".join(f"{x:.5f}" for x in (lat1, lng1, lat2, lng2))
    return cached("routes", key, fetch)


def walk_time(lat: float | None, lng: float | None, kind: str = "station") -> ToolResult:
    if kind not in KINDS:
        return missing(f"Unknown place type '{kind}'. Use one of {sorted(KINDS)}", PLACES_SOURCE)
    if lat is None or lng is None:
        return missing("The listing has no map position", PLACES_SOURCE)
    options = nearest_places(lat, lng, kind)
    if not options:
        return missing(f"No {kind} found in the bundled places", PLACES_SOURCE)
    best, method = None, "walking route (OSRM, OpenStreetMap)"
    try:
        routed = [(p, _route(lat, lng, p["lat"], p["lng"])) for p in options]
        routed = [(p, r) for p, r in routed if r]
        if routed:
            p, r = min(routed, key=lambda x: x[1]["minutes"])
            best = {"name": p["name"], "minutes": r["minutes"], "metres": r["metres"]}
    except httpx.HTTPError:
        pass
    if not best:
        p = options[0]
        method = "estimate: straight line x 1.3 at 80 m a minute (routing unavailable)"
        best = {"name": p["name"], "minutes": walk_estimate_min(p["straight_m"]), "metres": round(p["straight_m"] * 1.3)}
    best["method"] = method
    best["checked_options"] = [o["name"] for o in options]
    return found(best, f"{STATIONS_SOURCE if kind == 'station' else PLACES_SOURCE}; {method}")
