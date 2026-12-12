"""Save Greater Sydney's open train, metro and light rail stations from OpenStreetMap as data/stations-sydney.json.

Overture's station places include mislabelled and closed stations, so station walks use this list instead.
"""
import json
from datetime import date
from pathlib import Path

import httpx

Q = """[out:json][timeout:90];
(
  nwr["railway"="station"](-34.20,150.60,-33.55,151.35);
  nwr["railway"="halt"](-34.20,150.60,-33.55,151.35);
  nwr["railway"="tram_stop"](-34.20,150.60,-33.55,151.35);
  nwr["public_transport"="station"]["train"="yes"](-34.20,150.60,-33.55,151.35);
  nwr["public_transport"="station"]["subway"="yes"](-34.20,150.60,-33.55,151.35);
);
out center tags;"""
r = httpx.post("https://overpass-api.de/api/interpreter", data={"data": Q}, timeout=120,
               headers={"User-Agent": "vero-agents/0.1 (hackathon prototype)"})
r.raise_for_status()
rows = []
for e in r.json()["elements"]:
    t = e.get("tags", {})
    # Drop closed stations only. Heritage tags (historic=building etc.) are fine: Central is heritage-listed.
    if any(k.startswith(("disused:", "abandoned:", "razed:", "was:")) for k in t) or t.get("historic") == "railway_station" \
            or t.get("usage") == "tourism":
        continue
    if t.get("station") in ("miniature", "funicular") or not t.get("name"):
        continue
    lat, lng = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
    mode = "train" if t.get("train") == "yes" and t.get("railway") != "tram_stop" else "light rail" if t.get("railway") == "tram_stop" or t.get("station") == "light_rail" or t.get("light_rail") == "yes" \
        else "metro" if t.get("station") == "subway" or "metro" in t.get("network", "").lower() else "train"
    rows.append([t["name"], mode, round(lat, 6), round(lng, 6)])
rows = sorted({tuple(x) for x in rows})
out = {"about": f"OpenStreetMap (ODbL) railway=station/halt/tram_stop in Greater Sydney, disused and historic removed, fetched {date.today()}. Rows: [name, mode, lat, lng].",
       "fetched": date.today().isoformat(), "rows": [list(x) for x in rows]}
p = Path(__file__).resolve().parents[1] / "data" / "stations-sydney.json"
p.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(rows), "stations ->", p.name)
