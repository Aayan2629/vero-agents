"""Council data: development applications nearby, late-night areas, street trees.

DAs come from bundled NSW Planning Portal files (scripts/fetch_das.py), so every run sees the same rows.
Late-night areas and street trees are City of Sydney open data (ArcGIS, no key), cached after the first
call. Both only cover the City of Sydney council area; elsewhere the tools say so instead of guessing.
"""
from __future__ import annotations

from collections import Counter

import httpx

from ..data import bundled
from ..schemas import ToolResult, found, missing
from .geo import cached, metres

SIX = "https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Administrative_Boundaries_Theme/MapServer/8/query"
COS = "https://services1.arcgis.com/cNVyNtjGVZybOQWZ/arcgis/rest/services"
DA_FILES = {"sydney": "da-sydney.json", "waverley": "da-waverley.json"}
LATE_SOURCE = "City of Sydney DCP 2012, late night trading areas (2018 map)"
TREE_SOURCE = "City of Sydney street tree inventory (open data)"


def _arcgis(url: str, params: dict, tries: int = 3) -> dict:
    for i in range(tries):
        try:
            r = httpx.get(url, params={**params, "f": "json"}, timeout=30)
            r.raise_for_status()
            break
        except httpx.TimeoutException:
            if i == tries - 1:
                raise
    j = r.json()
    if "error" in j:
        raise httpx.HTTPError(str(j["error"]))
    return j


def council_of(lat: float, lng: float) -> str | None:
    """The council area the point is in, e.g. 'COUNCIL OF THE CITY OF SYDNEY'. From NSW Spatial Services."""
    def fetch():
        j = _arcgis(SIX, {"geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                          "spatialRel": "esriSpatialRelIntersects", "outFields": "councilname", "returnGeometry": "false"})
        f = j.get("features") or []
        return f[0]["attributes"]["councilname"] if f else None
    return cached("council", f"{lat:.4f},{lng:.4f}", fetch)


def _in_city_of_sydney(lat: float, lng: float) -> bool:
    return "CITY OF SYDNEY" in (council_of(lat, lng) or "").upper()

DA_SOURCE = "NSW Planning Portal Online DA data (open data)"
SIGNIFICANT = ("demolition", "residential flat", "shop top", "mixed use", "boarding", "seniors", "new multi")


def nearby_das(lat: float | None, lng: float | None, radius_m: int = 300) -> ToolResult:
    """Building work within 300 m that could change a rental. 'Determined' does not mean approved."""
    if lat is None or lng is None:
        return missing("The listing has no map position", DA_SOURCE)
    try:
        council = council_of(lat, lng) or ""
    except httpx.HTTPError as e:
        return missing(f"Council lookup failed: {e}", DA_SOURCE)
    file = next((f for k, f in DA_FILES.items() if k in council.lower()), None)
    if not file:
        return missing(f"No DA data bundled for {council.title() or 'this council'}", DA_SOURCE)
    seed = bundled(file)
    rows = [dict(zip(["lat", "lng", "storeys", "dwellings", "status", "type", "lodged", "address", "kinds", "cost"], r))
            for r in seed["rows"]]
    near = []
    for r in rows:
        d = metres(lat, lng, r["lat"], r["lng"])
        status, kind = str(r["status"]).lower(), str(r["kinds"]).lower()
        if d > radius_m or any(w in status for w in ("withdrawn", "rejected", "refused")) or "modification" in str(r["type"]).lower():
            continue
        # A fit-out or alteration inside an existing flat building isn't building work a renter would notice.
        minor = "alteration" in kind and not r["storeys"] and not r["dwellings"] and "demolition" not in kind
        if r["storeys"] >= 3 or r["dwellings"] >= 2 or (any(w in kind for w in SIGNIFICANT) and not minor):
            near.append({**r, "distance_m": d})
    near.sort(key=lambda r: r["distance_m"])
    seen = set()   # one entry per site
    near = [r for r in near if not ((r["address"], r["storeys"]) in seen or seen.add((r["address"], r["storeys"])))]
    return found(near[:12], f"{DA_SOURCE}, {seed['council']}", seed["fetched"])


def late_night(lat: float | None, lng: float | None, radius_m: int = 150) -> ToolResult:
    """Late night trading areas (and the 'main streets' to and from them) within 150 m on the council's 2018 map.
    It marks where late venues are managed, not which venues are open late. Info only: it never decides a verdict."""
    if lat is None or lng is None:
        return missing("The listing has no map position", LATE_SOURCE)
    try:
        if not _in_city_of_sydney(lat, lng):
            return missing("Only mapped inside the City of Sydney council area", LATE_SOURCE)
        def fetch():
            near = {"geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326, "returnGeometry": "false",
                    "spatialRel": "esriSpatialRelIntersects", "units": "esriSRUnit_Meter"}
            areas = _arcgis(f"{COS}/Sydney_Development_Control_Plan_2012/FeatureServer/9/query",
                            {**near, "distance": radius_m, "outFields": "TradingAreaType"})
            inside = _arcgis(f"{COS}/Sydney_Development_Control_Plan_2012/FeatureServer/9/query",
                             {**near, "outFields": "TradingAreaType"})
            streets = _arcgis(f"{COS}/Sydney_Development_Control_Plan_2012/FeatureServer/10/query",
                              {**near, "distance": 100, "returnCountOnly": "true"})
            return {"inside": sorted({f["attributes"]["TradingAreaType"] for f in inside.get("features") or []}),
                    "within_m": radius_m,
                    "nearby": dict(Counter(f["attributes"]["TradingAreaType"] for f in areas.get("features") or [])),
                    "main_street_segments_within_100m": streets.get("count", 0)}
        return found(cached("late-night", f"{lat:.5f},{lng:.5f},{radius_m}", fetch), LATE_SOURCE, "2018")
    except httpx.HTTPError as e:
        return missing(f"City of Sydney map call failed: {e}", LATE_SOURCE)


def trees(lat: float | None, lng: float | None, radius_m: int = 100) -> ToolResult:
    """Council street trees within 100 m: how many, the common kinds, typical height. Info only (rule R10)."""
    if lat is None or lng is None:
        return missing("The listing has no map position", TREE_SOURCE)
    try:
        if not _in_city_of_sydney(lat, lng):
            return missing("Only recorded inside the City of Sydney council area", TREE_SOURCE)
        def fetch():
            j = _arcgis(f"{COS}/Trees/FeatureServer/0/query",
                        {"geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                         "spatialRel": "esriSpatialRelIntersects", "units": "esriSRUnit_Meter", "distance": radius_m,
                         "where": "TreeType='Street Tree'", "outFields": "CommonName,TreeHeight", "returnGeometry": "false"})
            if j.get("exceededTransferLimit"):
                return None   # a cut-off list would make the count wrong
            rows = [f["attributes"] for f in j.get("features") or []]
            heights = sorted(r["TreeHeight"] for r in rows if r.get("TreeHeight"))
            return {"count": len(rows), "within_m": radius_m,
                    "kinds": [k for k, _ in Counter(r["CommonName"] for r in rows if r.get("CommonName")).most_common(3)],
                    "median_height_m": heights[len(heights) // 2] if heights else None}
        v = cached("trees", f"{lat:.5f},{lng:.5f},{radius_m}", fetch)
        return found(v, TREE_SOURCE) if v is not None else missing("Too many trees returned to count reliably", TREE_SOURCE)
    except httpx.HTTPError as e:
        return missing(f"City of Sydney map call failed: {e}", TREE_SOURCE)
