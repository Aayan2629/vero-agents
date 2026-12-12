from vero.schemas import Comparable, Listing
from vero.tools import agreed_rent, find_comparables, rent_gap, walk_time
from vero.tools.geo import metres, walk_estimate_min


def test_agreed_rent_exact_cell():
    r = agreed_rent("2000", "unit", 1)
    assert r.ok and r.value["median"] == 900 and r.value["bonds"] == 2254


def test_agreed_rent_refuses_to_guess():
    assert not agreed_rent("3000", "unit", 1).ok      # not NSW
    assert not agreed_rent("2000", "studio", 1).ok    # no bond split for studios
    assert not agreed_rent("2000", "unit", 7).ok


def test_rent_gap():
    r = rent_gap(760, [700, 680, 690, 650, 720])
    assert r.value["median"] == 690 and r.value["gap_pct"] == 10.1 and r.value["n"] == 5
    assert not rent_gap(760, []).ok


def _listing(**kw):
    base = dict(id="X", address="1 Test St", suburb="Newtown", postcode="2042", type="unit", beds=2,
                rent_weekly=760, seen="2026-12-11", ad_text="Test ad")
    return Listing(**{**base, **kw})


def test_comparables_flags_old_and_mismatched():
    l = _listing(comparables=[
        Comparable(address="a", rent_weekly=700, beds=2, type="unit", seen="2026-12-01"),
        Comparable(address="b", rent_weekly=900, beds=3, type="unit", seen="2026-12-01"),
        Comparable(address="c", rent_weekly=650, beds=2, type="unit", seen="2026-08-01"),
    ])
    rows = find_comparables(l).value
    assert [r["same_type_and_beds"] for r in rows] == [True, False, True]
    assert [r["too_old"] for r in rows] == [False, False, True]
    assert not find_comparables(_listing()).ok


def test_walk_time_needs_a_position():
    assert not walk_time(None, None).ok


def test_geo_helpers():
    assert 1100 < metres(-33.8975, 151.1790, -33.8880, 151.1745) < 1200   # roughly Newtown to Macdonaldtown
    assert walk_estimate_min(800) == 13


def test_microburbs_offline(monkeypatch):
    """The Microburbs tool, with the feed faked so the test needs no key or internet."""
    from vero.schemas import Listing
    from vero.tools import microburbs as mb
    assert mb.microburbs_name("glebe") == "Glebe (NSW)"
    assert mb.microburbs_name("Newtown") is None
    ads = [
        {"address": {"street": "Unit 1, 10 Test St"}, "attributes": {"bedrooms": 1, "bathrooms": 1}, "price": 700,
         "property_type": "Unit", "property_type_raw": "apartment", "listing_date": "2026-10-20",
         "coordinates": {"latitude": -33.8830, "longitude": 151.2110}},
        {"address": {"street": "2 Test St"}, "attributes": {"bedrooms": 1}, "price": 650,
         "property_type": "Unit", "property_type_raw": "Studio", "listing_date": None},
        {"address": {"street": "3 Test St"}, "attributes": {"bedrooms": 2}, "price": 900, "property_type": "Unit"},
        {"address": {"street": "Unit 5, 120 Albion Street"}, "attributes": {"bedrooms": 1}, "price": 780, "property_type": "Unit"},
    ]
    monkeypatch.setenv("MICROBURBS_KEY", "fake")
    monkeypatch.setattr(mb, "rentals_in", lambda suburb, refresh=False: ads)
    l = Listing(id="T1", address="5/120 Albion Street", suburb="Surry Hills", postcode="2010", type="unit", beds=1,
                rent_weekly=780, seen="2026-12-12", ad_text="x", lat=-33.8823, lng=151.2109)
    r = mb.fetch_comparables(l)
    comps = r.value["comparables"]
    assert [c.address for c in comps] == ["Unit 1, 10 Test St", "2 Test St"]   # 2-bed and the home itself left out
    assert comps[0].distance_m and comps[1].type == "studio" and r.value["as_of"] == "2026-10-20"
    l.comparables, l.comparables_as_of = comps, r.value["as_of"]
    rows = find_comparables(l).value
    assert rows[0]["age_days"] == 0 and not rows[0]["too_old"]   # aged from the snapshot date, not today
    assert rows[1]["too_old"]                                     # no date, so it can't count
    assert not mb.fetch_comparables(l.model_copy(update={"suburb": "Newtown"})).ok


def test_rent_rules():
    """R2 to R4 with VERO's thresholds."""
    from vero.rules import rent_verdict
    assert rent_verdict(4, 30.0) == "no_verdict"      # R2: under 5 ads
    assert rent_verdict(6, 30.0) == "a_bit_high"      # R3: 5-7 ads caps it
    assert rent_verdict(8, 8.5) == "high"             # R4: 8+ ads and over 8%
    assert rent_verdict(20, 8.0) == "a_bit_high"
    assert rent_verdict(20, 3.0) == "fair"
    assert rent_verdict(20, -9.0) == "low"
    assert rent_verdict(6, -20.0) == "fair"           # too few ads to call it low


def test_label_page_saves(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from vero import labels, label_web
    from vero.data import list_listings
    tests = list_listings("test")
    if not tests:
        return
    monkeypatch.setattr(labels, "LABELS", tmp_path)
    monkeypatch.setattr(label_web, "label_path", lambda i, b: tmp_path / f"{i}.{b}.json")
    l = tests[0]
    quote = " ".join(l.ad_text.split()[:3])
    c = TestClient(label_web.app)
    assert c.get(f"/api/listing/{l.id}").status_code == 200
    bad = c.post(f"/api/listing/{l.id}", json={"rent_verdict": "fair", "rent_basis": "x", "answers": [{"quote": "not in the ad at all zz", "truth": "true"}]})
    assert bad.status_code == 400
    ok = c.post(f"/api/listing/{l.id}", json={"rent_verdict": "fair", "rent_basis": "x",
                                               "answers": [{"quote": quote, "truth": "false", "how": "x"}, {"quote": quote, "truth": "skip"}]})
    assert ok.status_code == 200 and ok.json()["claims"] == 1
    assert (tmp_path / f"{l.id}.aayan.json").exists()


def test_scoring_counts_overclaims_and_missed():
    from vero.labels import ClaimLabel, Label
    from vero.score import score_report
    lab = Label(id="X", by="t", rent_verdict="no_verdict", rent_basis="", claims=[
        ClaimLabel(quote="Short stroll to Central Station", truth="false", how=""),
        ClaimLabel(quote="close to cafes", truth="cant_tell", how=""),
        ClaimLabel(quote="quiet street", truth="cant_tell", how="")])
    rep = {"rent": {"verdict": "high"}, "claims": [
        {"quote": "Short stroll to Central", "status": "true"},
        {"quote": "close to cafes and bars", "status": "true"}]}
    s = score_report(rep, lab)
    assert not s["rent_ok"] and s["rent_over"]
    assert s["found"] == 2 and s["missed"] == 1
    assert s["flipped"] == 1 and s["overclaim"] == 1
    assert s["right_all"] == 1   # the missed 'quiet street' counts as not vouched for


def test_cut_claim_counts_as_cant_tell():
    from vero.labels import ClaimLabel, Label
    from vero.score import score_report
    lab = Label(id="X", by="t", rent_verdict="fair", rent_basis="", claims=[ClaimLabel(quote="leafy street", truth="cant_tell", how="")])
    s = score_report({"rent": {"verdict": "fair"}, "claims": [{"quote": "leafy street", "status": "cut"}]}, lab)
    assert s["right"] == 1 and s["cut"] == 1 and s.get("overclaim", 0) == 0
