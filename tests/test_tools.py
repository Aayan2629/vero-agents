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
