"""Median agreed rent for the postcode, from NSW bond lodgements (same table as the extension).

A guide to what tenants actually agreed to pay across the whole postcode. Never this home's fair rent.
Only an exact match counts: postcode + home type + bedrooms. Otherwise no answer, no guessing.
"""
from __future__ import annotations

import re

from ..data import bundled
from ..schemas import ToolResult, found, missing

SOURCE = "NSW Fair Trading rental bond lodgements (CC BY)"
TYPE_KEY = {"unit": "F", "house": "H", "townhouse": "T"}


def agreed_rent(postcode: str, home_type: str, beds: int) -> ToolResult:
    table = bundled("agreed-rents.json")
    as_of = f"{table['from']} to {table['to']}"
    if not re.fullmatch(r"2\d{3}", str(postcode or "")):
        return missing(f"'{postcode}' is not a NSW postcode", SOURCE)
    if home_type not in TYPE_KEY:
        return missing(f"No bond data split for type '{home_type}'", SOURCE)
    if not 1 <= int(beds) <= 5:
        return missing("Bond data covers 1 to 5 bedrooms only", SOURCE)
    key = f"{TYPE_KEY[home_type]}{int(beds)}"
    cell = table["cells"].get(str(postcode), {}).get(key)
    if not cell:
        return missing(f"Fewer than {table['min']} bonds for {beds}-bed {home_type}s in {postcode}", SOURCE)
    median, low, high, bonds = cell
    return found(
        {"postcode": str(postcode), "type": home_type, "beds": int(beds),
         "median": median, "p25": low, "p75": high, "bonds": bonds},
        SOURCE, as_of,
    )
