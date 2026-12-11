"""Loading listings and the bundled datasets."""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from .paths import DATA, SPLITS
from .schemas import Listing


@cache
def bundled(name: str) -> dict:
    return json.loads((DATA / name).read_text())


def listing_path(listing_id: str) -> tuple[str, Path] | None:
    for split, folder in SPLITS.items():
        p = folder / f"{listing_id}.json"
        if p.exists():
            return split, p
    return None


def load_listing(listing_id: str) -> tuple[str, Listing]:
    hit = listing_path(listing_id)
    if not hit:
        raise FileNotFoundError(f"No listing called {listing_id} in data/inbox, data/dev or data/test")
    split, p = hit
    return split, Listing.model_validate_json(p.read_text())


def list_listings(split: str) -> list[Listing]:
    return [Listing.model_validate_json(p.read_text()) for p in sorted(SPLITS[split].glob("*.json"))]


def save_listing(listing: Listing, split: str = "inbox") -> Path:
    p = SPLITS[split] / f"{listing.id}.json"
    p.write_text(listing.model_dump_json(indent=2) + "\n")
    return p


def next_id() -> str:
    taken = {p.stem for folder in SPLITS.values() for p in folder.glob("L*.json")}
    n = 1
    while f"L{n:02d}" in taken:
        n += 1
    return f"L{n:02d}"
