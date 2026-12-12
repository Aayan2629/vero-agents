"""A local page for writing the test answers fast: `vero label-web`, then open http://127.0.0.1:8765.

Phrases are pre-picked (label_prep.py); the labeller clicks True / False / Can't tell / Not a claim after checking
the Google Maps walking route. Saves the same files as `vero label` (data/labels/<id>.<who>.json). Local only.
"""
from __future__ import annotations

import json

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import tools
from .data import list_listings, load_listing
from .label_draft import DRAFTS
from .label_prep import PHRASES, maps_link
from .labels import ClaimLabel, Label, label_path, save_label
from .paths import ROOT
from .rules import rent_facts

app = FastAPI(title="VERO labelling")
PAGE = ROOT / "vero" / "static" / "label.html"


def _phrases() -> dict:
    return json.loads(PHRASES.read_text()) if PHRASES.exists() else {}


@app.get("/")
def page():
    return FileResponse(PAGE)


@app.get("/api/listings")
def listings(by: str = "aayan"):
    ph = _phrases()
    out = []
    for l in list_listings("test"):
        p = label_path(l.id, by)
        out.append({"id": l.id, "home": f"{l.beds}-bed {l.type}, {l.suburb}", "rent": l.rent_weekly,
                    "done": p.exists(), "phrases": len(ph.get(l.id, []))})
    return out


@app.get("/api/listing/{lid}")
def listing(lid: str, by: str = "aayan"):
    split, l = load_listing(lid)
    if split != "test":
        raise HTTPException(404, "Only test listings are labelled here")
    f = rent_facts(l)
    agreed = tools.agreed_rent(l.postcode, l.type, l.beds)
    p = label_path(l.id, by)
    existing = json.loads(p.read_text()) if p.exists() else None
    return {"id": l.id, "home": f"{l.beds}-bed {l.type}, {l.address}, {l.suburb}", "rent": l.rent_weekly,
            "ad_text": l.ad_text, "source_url": l.source_url, "facts": f,
            "agreed_median": agreed.value["median"] if agreed.ok else None,
            "map": maps_link(l.lat, l.lng, "", l.suburb), "suburb": l.suburb, "lat": l.lat, "lng": l.lng,
            "phrases": _phrases().get(l.id, []), "existing": existing,
            "drafts": (json.loads(DRAFTS.read_text()) if DRAFTS.exists() else {}).get(l.id, {})}


class Answer(BaseModel):
    quote: str
    truth: str            # true, false, cant_tell, skip
    how: str = ""


class Submit(BaseModel):
    by: str = "aayan"
    rent_verdict: str
    rent_basis: str
    answers: list[Answer]
    notes: str = ""
    from_drafts: bool = False


@app.post("/api/listing/{lid}")
def save(lid: str, s: Submit):
    split, l = load_listing(lid)
    if split != "test":
        raise HTTPException(404, "Only test listings are labelled here")
    ad = " ".join(l.ad_text.lower().split())
    claims = []
    for a in s.answers:
        if a.truth == "skip":
            continue
        if " ".join(a.quote.lower().split()) not in ad:
            raise HTTPException(400, f"Not in the ad word for word: {a.quote}")
        claims.append(ClaimLabel(quote=a.quote, truth=a.truth, how=a.how or "Google Maps check"))
    path = save_label(Label(id=l.id, by=s.by.strip().lower(), rent_verdict=s.rent_verdict, rent_basis=s.rent_basis,
                            claims=claims, notes=s.notes + " · labelled on the web page (phrases pre-picked by the model)"
                            + (" · answers pre-filled by Claude from OpenStreetMap walk times using aayan's rules, then reviewed and saved by the labeller" if s.from_drafts else "")))
    return {"saved": path.name, "claims": len(claims)}
