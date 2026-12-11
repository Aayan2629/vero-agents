"""Similar rental ads from Microburbs, the same feed the VERO extension uses.

Approved by Aayan on 12 Dec 2026. The key lives in .env (MICROBURBS_KEY), never in code or git.
A hackathon key (ht26_...) only covers the City of Sydney's 29 suburbs; anything else is a 403.
The ads are fetched once when a listing is collected and saved into the listing file, so every
eval run sees exactly the same similar ads and judges can replay without a key.
"""
from __future__ import annotations

import os
import re
import time
from datetime import date
from urllib.parse import quote

import httpx

from ..schemas import Comparable, Listing, ToolResult, found, missing
from .geo import cached, metres

SOURCE = "Microburbs advertised rents (ads, not signed leases)"
PUBLIC = "https://api.microburbs.com.au/v1"
HACK = "https://api-ht.microburbs.com.au/v1"

# The suburbs a ht26_ key covers, written the way Microburbs writes them.
COVERED = ["Alexandria", "Barangaroo", "Beaconsfield (NSW)", "Camperdown (NSW)", "Centennial Park (NSW)", "Chippendale",
           "Darlinghurst", "Darlington (Sydney - NSW)", "Dawes Point", "Elizabeth Bay", "Erskineville", "Eveleigh",
           "Forest Lodge", "Glebe (NSW)", "Haymarket", "Millers Point", "Moore Park", "Potts Point", "Pyrmont", "Redfern",
           "Rosebery (NSW)", "Rushcutters Bay", "Surry Hills", "Sydney", "The Rocks (Sydney - NSW)", "Ultimo",
           "Waterloo (NSW)", "Woolloomooloo", "Zetland"]


def _key() -> str | None:
    return (os.environ.get("MICROBURBS_KEY") or "").strip() or None


def _base(key: str) -> str:
    b = (os.environ.get("MICROBURBS_BASE") or "").strip().rstrip("/")
    if b:
        return b if b.endswith("/v1") else b + "/v1"
    return HACK if key.startswith("ht") and "_" in key[:6] else PUBLIC


def microburbs_name(suburb: str) -> str | None:
    """'glebe' -> 'Glebe (NSW)'. None when the hackathon key doesn't cover the suburb."""
    s = re.sub(r"[,\s]+(nsw|new south wales)\b.*$", "", suburb.strip().lower())
    for name in COVERED:
        if s in (name.lower(), name.split(" (")[0].lower()):
            return name
    return None


def _get(path: str) -> dict:
    key = _key()
    for i in range(4):
        r = httpx.get(_base(key) + path, headers={"Authorization": f"Bearer {key}"}, timeout=20)
        if r.status_code in (429,) or r.status_code >= 500:
            time.sleep(float(r.headers.get("retry-after") or 0.6 * 2 ** i))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()
    return {}


def _type(ad: dict) -> str:
    raw = (ad.get("property_type_raw") or "").lower()
    if "studio" in raw:
        return "studio"
    t = (ad.get("property_type") or "").lower()
    return {"house": "house", "townhouse": "townhouse"}.get(t, "unit")


def rentals_in(suburb: str, refresh: bool = False) -> list[dict]:
    """Every for-rent ad Microburbs has for the suburb. Cached by day, so repeat lookups cost no credits."""
    name = microburbs_name(suburb)
    bucket_key = f"{name}|{date.today().isoformat()}"
    fetch = lambda: (_get(f"/suburbs/{quote(name)}/listings/for-rent?limit=300").get("data") or {}).get("results") or []
    if refresh:
        return fetch()
    return cached("microburbs-rent", bucket_key, fetch)


def fetch_comparables(listing: Listing, refresh: bool = False) -> ToolResult:
    """Ads in the same suburb with the same bedrooms (any type, so the flags can show why one is left out).
    The home itself is skipped. The rent agent still decides which ones count."""
    if not _key():
        return missing("No MICROBURBS_KEY in .env", SOURCE)
    if not microburbs_name(listing.suburb):
        return missing(f"{listing.suburb} is outside the hackathon key's area (City of Sydney's 29 suburbs)", SOURCE)
    try:
        ads = rentals_in(listing.suburb, refresh)
    except httpx.HTTPError as e:
        return missing(f"Microburbs call failed: {e}", SOURCE)
    here = {"lat": listing.lat, "lng": listing.lng} if listing.lat is not None else None
    me = listing.address.lower().replace("unit ", "").replace(" ", "")
    out = []
    for ad in ads:
        price, attrs = ad.get("price") or 0, ad.get("attributes") or {}
        beds = round(attrs.get("bedrooms") or 0)
        if not (100 < price < 20000) or beds != listing.beds:
            continue
        street = (ad.get("address") or {}).get("street") or ad.get("area_name") or ""
        c = ad.get("coordinates") or {}
        pos = {"lat": c.get("latitude"), "lng": c.get("longitude")} if c.get("latitude") is not None else None
        d = metres(here["lat"], here["lng"], pos["lat"], pos["lng"]) if here and pos else None
        # The listing itself: same address text, or same spot and same price.
        if street.lower().replace("unit ", "").replace(",", "/", 1).replace(" ", "") == me or (d is not None and d < 40 and price == listing.rent_weekly):
            continue
        out.append(Comparable(
            address=street, rent_weekly=round(price), beds=beds, type=_type(ad), seen=ad.get("listing_date") or None,
            distance_m=round(d) if d is not None else None, baths=round(attrs["bathrooms"]) if attrs.get("bathrooms") is not None else None,
            parking=round(attrs["garage_spaces"]) if attrs.get("garage_spaces") is not None else None,
            lat=pos and pos["lat"], lng=pos and pos["lng"], gnaf=ad.get("gnaf_pid"),
            notes=f"Microburbs type: {ad.get('property_type_raw') or ad.get('property_type') or '?'}", source=SOURCE))
    out.sort(key=lambda x: x.distance_m if x.distance_m is not None else 10**9)
    newest = max((a.get("listing_date") or "" for a in ads), default="") or None
    return found({"comparables": out, "as_of": newest, "suburb_ads": len(ads)}, SOURCE, newest)
