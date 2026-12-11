"""Distances, a disk cache and geocoding. Plain code, no AI."""
from __future__ import annotations

import json
import math
import time
from typing import Any, Callable

import httpx

from ..paths import CACHE

USER_AGENT = "vero-agents/0.1 (hackathon prototype)"


def metres(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    r = math.pi / 180
    d_lat, d_lng = (lat2 - lat1) * r, (lng2 - lng1) * r
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin(d_lng / 2) ** 2
    return round(2 * 6371000 * math.asin(math.sqrt(h)))


def walk_estimate_min(straight_m: float) -> int:
    """Same rule as the extension: streets are ~1.3x the straight line, walking 80 m a minute."""
    return max(1, round(straight_m * 1.3 / 80))


def cached(bucket: str, key: str, fetch: Callable[[], Any]) -> Any:
    """Keep answers on disk so repeat runs are free and the demo works offline."""
    CACHE.mkdir(exist_ok=True)
    path = CACHE / f"{bucket}.json"
    store = json.loads(path.read_text()) if path.exists() else {}
    if key not in store:
        store[key] = fetch()
        path.write_text(json.dumps(store, indent=1))
    return store[key]


_last_geocode = 0.0


def geocode(address: str) -> dict | None:
    """OpenStreetMap Nominatim. Its policy allows 1 request a second, so we wait between calls.

    Returns {"lat", "lng", "exact"}. exact is False when only the street (not the house number) matched,
    which can be a kilometre off on a long street, so the caller should ask for the real position."""
    def fetch():
        global _last_geocode
        wait = 1.1 - (time.time() - _last_geocode)
        if wait > 0:
            time.sleep(wait)
        _last_geocode = time.time()
        res = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": address, "format": "json", "limit": 1, "countrycodes": "au", "addressdetails": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=10,
        )
        res.raise_for_status()
        hits = res.json()
        if not hits:
            return None
        h = hits[0]
        return {"lat": float(h["lat"]), "lng": float(h["lon"]), "exact": "house_number" in (h.get("address") or {})}

    return cached("geocode-v2", address.lower().strip(), fetch)
