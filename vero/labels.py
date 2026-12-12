"""Hand-written right answers. One file per listing per person: data/labels/<id>.<who>.json"""
from __future__ import annotations

import json
from datetime import date
from typing import Literal

from pydantic import BaseModel

from .paths import LABELS

Truth = Literal["true", "false", "cant_tell"]


class ClaimLabel(BaseModel):
    quote: str            # words copied from the ad
    truth: Truth
    how: str              # how the labeller checked it


class Label(BaseModel):
    id: str
    by: str
    on: str = date.today().isoformat()
    rent_verdict: Literal["fair", "a_bit_high", "high", "low", "no_verdict"]
    rent_basis: str
    claims: list[ClaimLabel] = []
    notes: str = ""


def label_path(listing_id: str, by: str):
    return LABELS / f"{listing_id}.{by}.json"


def save_label(label: Label):
    LABELS.mkdir(exist_ok=True)
    p = label_path(label.id, label.by)
    p.write_text(json.dumps(label.model_dump(), indent=2, ensure_ascii=False) + "\n")
    return p


def all_labels() -> dict[str, dict[str, Label]]:
    """{listing id: {labeller: Label}}"""
    out: dict[str, dict[str, Label]] = {}
    for p in sorted(LABELS.glob("L*.json")):
        lab = Label.model_validate_json(p.read_text())
        out.setdefault(lab.id, {})[lab.by] = lab
    return out
