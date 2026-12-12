"""Save the NSW Planning Portal's online DAs for one council as data/da-<slug>.json.

Run once; the file is bundled so every eval run sees the same building-work data.
  python scripts/fetch_das.py "Council of the City of Sydney" sydney
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx

URL = "https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineDA"
council, slug = sys.argv[1], sys.argv[2]
since = (date.today() - timedelta(days=730)).isoformat()


def page(n: int) -> dict:
    headers = {"PageSize": "1000", "PageNumber": str(n),
               "filters": json.dumps({"filters": {"CouncilName": [council], "LodgementDateFrom": since}})}
    for _ in range(3):
        try:
            return httpx.get(URL, headers=headers, timeout=90).json()
        except httpx.HTTPError:
            continue
    raise SystemExit(f"page {n} failed")


def trim(a: dict):
    loc = (a.get("Location") or [{}])[0]
    try:
        lat, lng = float(loc["Y"]), float(loc["X"])
    except (KeyError, TypeError, ValueError):
        return None
    kinds = "; ".join(t.get("DevelopmentType", "") for t in a.get("DevelopmentType") or [])[:90]
    return [lat, lng, a.get("NumberOfStoreys") or 0, a.get("NumberOfNewDwellings") or 0, a.get("ApplicationStatus"),
            a.get("ApplicationType"), (a.get("LodgementDate") or "")[:10], (loc.get("FullAddress") or "").title(), kinds,
            round(a.get("CostOfDevelopment") or 0)]


first = page(1)
apps = list(first.get("Application") or [])
for n in range(2, (first.get("TotalPages") or 1) + 1):
    apps += page(n).get("Application") or []
rows = [r for r in map(trim, apps) if r]
out = {"about": f"NSW Planning Portal Online DA data (open data), {council}, lodged since {since}, fetched {date.today()}. "
                "Rows: [lat,lng,storeys,newDwellings,status,type,lodged,address,devTypes,cost].",
       "council": council, "fetched": date.today().isoformat(), "rows": rows}
p = Path(__file__).resolve().parents[1] / "data" / f"da-{slug}.json"
p.write_text(json.dumps(out, separators=(",", ":")))
print(f"{len(apps)} applications, {len(rows)} with a position -> {p.name} ({p.stat().st_size // 1024} KB)")
