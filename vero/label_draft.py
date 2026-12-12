"""Draft answers for the labelling page, for the labeller to review and save.

Rules come from the labeller's own answers on L01, L03 and L04:
  "moments", "stroll", "steps", "doorstep" -> true if the walk is 5 min or less
  "walk", "close", "near", "walking distance", or a bare place name -> 15 min or less
  a stated number of minutes -> that number plus 2
  "heart of"/"in" the listing's own suburb -> true
  no named place (vague cafes, "transport") -> can't tell; parking or a car space -> not a claim
  place not found on the map -> can't tell
Walk times come from the same OpenStreetMap routing tool the agents use, so drafts are not independent until
the labeller checks them. Saved to data/labels/_drafts.json (local).
"""
from __future__ import annotations

import json
import re

from .data import list_listings
from .label_prep import PHRASES
from .labels import label_path
from .paths import LABELS
from .tools.places import walk_to

DRAFTS = LABELS / "_drafts.json"
SHORT = r"moment|stroll|step|doorstep|footstep|at your door|right next|across the road|opposite"
PARKING = r"parking|car space|carspace|garage|car park|lock-up"


def limit(quote: str) -> int:
    q = quote.lower()
    m = re.search(r"(\d+)\s*(?:-|to)?\s*(?:min|minute)", q)
    if m:
        return int(m.group(1)) + 2
    return 5 if re.search(SHORT, q) else 15


def draft_one(l, p: dict) -> dict:
    q, place = p["quote"], p["place"].strip()
    if re.search(PARKING, q.lower()):
        return {"truth": "skip", "how": "Parking: not a location claim"}
    if not place:
        return {"truth": "cant_tell", "how": "No named place to check"}
    if place.lower() in (l.suburb.lower(), l.suburb.lower() + " village") and re.search(r"\bheart of\b|\bin\b|located", q.lower()):
        return {"truth": "true", "how": f"The home's address is in {l.suburb}"}
    res = walk_to(l.lat, l.lng, [place])
    hit = (res.value or [{}])[0] if res.ok else {}
    if not hit.get("matched"):
        return {"truth": "cant_tell", "how": f"Couldn't find {place} on the map"}
    mins, cap = hit["minutes"], limit(q)
    return {"truth": "true" if mins <= cap else "false", "min": mins,
            "how": f"Walk to {hit['matched']}: {mins} min (limit {cap} min for this wording)"}


def draft_all(by: str = "aayan", on_done=None) -> dict:
    phrases = json.loads(PHRASES.read_text())
    drafts = json.loads(DRAFTS.read_text()) if DRAFTS.exists() else {}
    for l in list_listings("test"):
        if l.id in drafts or label_path(l.id, by).exists():
            continue
        drafts[l.id] = {p["quote"]: draft_one(l, p) for p in phrases.get(l.id, [])}
        DRAFTS.write_text(json.dumps(drafts, indent=1, ensure_ascii=False))
        if on_done:
            on_done(l.id, drafts[l.id])
    return drafts


KIND_WORDS = [("station", r"station|train|metro|light rail|transport|bus"),
              ("supermarket", r"coles|woolworths|aldi|supermarket|shop|grocer|village|mall|centre"),
              ("gym", r"gym|fitness"),
              ("venue", r"cafe|café|bar|restaurant|dining|pub|eat|food|nightlife")]


def add_nearest_minutes(by: str = "aayan") -> int:
    """Give every draft row a walking time: for vague phrases, to the nearest place of that kind (info only)."""
    from .data import load_listing
    from .tools.maps import walk_time
    drafts = json.loads(DRAFTS.read_text())
    added = 0
    for lid, rows in drafts.items():
        _, l = load_listing(lid)
        for q, d in rows.items():
            if "min" in d or d["truth"] == "skip":
                continue
            kind = next((k for k, rx in KIND_WORDS if re.search(rx, q.lower())), None)
            if "nothing to measure" in d["how"] or "nearest" in d["how"]:
                continue
            if not kind:
                d["how"] += " · nothing to measure: search it on Google Maps if you want"
                continue
            r = walk_time(l.lat, l.lng, kind)
            if r.ok:
                d["min"] = r.value["minutes"]
                d["how"] += f" · nearest {kind.replace('venue', 'cafe/bar')}: {r.value['name']}, {r.value['minutes']} min"
                added += 1
    DRAFTS.write_text(json.dumps(drafts, indent=1, ensure_ascii=False))
    return added
