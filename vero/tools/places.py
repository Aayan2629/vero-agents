"""Walking time to a place the ad names ("stroll to Central Station", "moments from Oxford Street").

Lookup order, nearest match within a few kilometres wins:
  1. Stations: OpenStreetMap station list (bundled)
  2. Shops, gyms and venues by name or brand: Overture places (bundled)
  3. Streets, parks and anything else named: OpenStreetMap Nominatim, bounded to about 3 km around the home,
     measured to the feature's nearest edge (its outline), not its centre. The name must match.
Routes: OSRM foot routing, as for the other walks. Everything is cached on disk.
"""
from __future__ import annotations

import re
import time

import httpx

from ..data import bundled
from ..schemas import ToolResult, found, missing
from .geo import USER_AGENT, cached, metres, walk_estimate_min
from .maps import _route

SOURCE = "OpenStreetMap (stations, Nominatim) and Overture places; walking routes from OSRM"
STATION_WORDS = r"\b(railway|train|metro|light rail|tram|station|stop|interchange)\b"
_last_nominatim = 0.0


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def _station(lat, lng, name):
    want = _norm(re.sub(STATION_WORDS, "", name, flags=re.I))
    if not want or not re.search(STATION_WORDS, name, re.I) and want not in ("central", "town hall", "wynyard", "museum"):
        return None
    rows = [r for r in bundled("stations-sydney.json")["rows"] if _norm(r[0]) == want]
    if not rows:
        return None
    rank = {"train": 0, "metro": 1, "light rail": 2}
    if re.search(r"light rail|tram", name, re.I):
        rank = {"light rail": 0, "metro": 1, "train": 2}
    r = min(rows, key=lambda r: (rank.get(r[1], 3), metres(lat, lng, r[2], r[3])))
    return {"matched": f"{r[0]} ({r[1]} station)", "lat": r[2], "lng": r[3], "found_in": "OpenStreetMap stations"}


def _overture(lat, lng, name):
    want = _norm(name)
    rows = [r for r in bundled("places-sydney.json")["rows"]
            if (_norm(r[1]) == want or (r[2] and _norm(r[2]) == want)) and metres(lat, lng, r[3], r[4]) < 5000]
    if not rows:
        return None
    r = min(rows, key=lambda r: metres(lat, lng, r[3], r[4]))
    return {"matched": r[1], "lat": r[3], "lng": r[4], "found_in": "Overture places"}


def _same_name(asked: str, found: str) -> bool:
    a, f = _norm(re.sub(STATION_WORDS, "", asked, flags=re.I)), _norm(found)
    return bool(a) and (a == f or f.startswith(a + " ") or a.startswith(f + " ") or f" {a} " in f" {f} ")


def _points(geo: dict) -> list[tuple[float, float]]:
    out, stack = [], [geo.get("coordinates")]
    while stack:
        c = stack.pop()
        if isinstance(c, list) and len(c) == 2 and all(isinstance(x, (int, float)) for x in c):
            out.append((c[1], c[0]))
        elif isinstance(c, list):
            stack.extend(c)
    return out


def _nominatim(lat, lng, name):
    def fetch():
        global _last_nominatim
        wait = 1.1 - (time.time() - _last_nominatim)
        if wait > 0:
            time.sleep(wait)
        _last_nominatim = time.time()
        box = f"{lng - 0.03},{lat + 0.03},{lng + 0.03},{lat - 0.03}"
        r = httpx.get("https://nominatim.openstreetmap.org/search", timeout=20, headers={"User-Agent": USER_AGENT},
                      params={"q": name, "format": "json", "limit": 8, "viewbox": box, "bounded": 1, "countrycodes": "au",
                              "polygon_geojson": 1, "polygon_threshold": 0.00005})
        r.raise_for_status()
        best = None
        for h in r.json():
            label = h.get("name") or h.get("display_name", "").split(",")[0]
            if not _same_name(name, label):
                continue
            pts = _points(h.get("geojson") or {}) or [(float(h["lat"]), float(h["lon"]))]
            for pt in pts:
                d = metres(lat, lng, *pt)
                if best is None or d < best[0]:
                    best = (d, pt, label)
        return None if best is None else {"matched": best[2], "lat": best[1][0], "lng": best[1][1],
                                          "found_in": "OpenStreetMap (Nominatim), nearest edge"}

    return cached("named-nominatim-v2", f"{lat:.4f},{lng:.4f}|{name.lower()}", fetch)


def find_place(lat: float, lng: float, name: str) -> dict | None:
    for look in (_station, _overture, _nominatim):
        try:
            hit = look(lat, lng, name)
        except httpx.HTTPError:
            hit = None
        if hit:
            return hit
    return None


def walk_to(lat: float | None, lng: float | None, names: list[str]) -> ToolResult:
    if lat is None or lng is None:
        return missing("The listing has no map position", SOURCE)
    if not names:
        return missing("The ad names no specific places", SOURCE)
    out = []
    for name in names:
        hit = find_place(lat, lng, name)
        if not hit:
            out.append({"asked": name, "matched": None, "reason": "not found within about 3 km"})
            continue
        straight = metres(lat, lng, hit["lat"], hit["lng"])
        try:
            r = _route(lat, lng, hit["lat"], hit["lng"])
        except httpx.HTTPError:
            r = None
        walk = ({"minutes": r["minutes"], "metres": r["metres"], "method": "walking route (OSRM)"} if r else
                {"minutes": walk_estimate_min(straight), "metres": round(straight * 1.3),
                 "method": "estimate: straight line x 1.3 at 80 m a minute"})
        out.append({"asked": name, "matched": hit["matched"], "found_in": hit["found_in"], **walk})
    return found(out, SOURCE)
