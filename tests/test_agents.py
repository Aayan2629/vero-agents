"""The agent team and baseline with a fake model: no API key, no network for the model."""
import json
import types

import pytest

from vero import evidence, llm
from vero.agents import shapes, single, team
from vero.schemas import Listing


def listing(**kw):
    base = dict(id="T01", address="1 Test St", suburb="Surry Hills", postcode="2010", type="unit", beds=1,
                rent_weekly=900, seen="2026-12-12", ad_text="2 min walk to Central! Quiet leafy street. Stunning views.",
                lat=-33.8840, lng=151.2100, comparables=[])
    return Listing(**(base | kw))


class Fake:
    """Answers by output shape. `script` maps a shape name to a list of answers, used in order."""
    def __init__(self, script):
        self.script = {k: list(v) for k, v in script.items()}
        self.calls = []
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(parse=self.parse))

    def parse(self, **kw):
        name = kw["output_format"].__name__
        self.calls.append((name, kw))
        out = kw["output_format"].model_validate(self.script[name].pop(0))
        return types.SimpleNamespace(parsed_output=out, stop_reason="end_turn",
                                     usage=types.SimpleNamespace(input_tokens=100, output_tokens=20))


EV = {"walk_time_station": {"ok": True, "value": {"name": "Central (train)", "minutes": 9}, "source": "OSM", "as_of": None, "reason": None},
      "walk_time_supermarket": {"ok": True, "value": {"minutes": 3}, "source": "s", "as_of": None, "reason": None},
      "walk_time_gym": {"ok": True, "value": {"minutes": 3}, "source": "s", "as_of": None, "reason": None},
      "walk_time_venue": {"ok": True, "value": {"minutes": 1}, "source": "s", "as_of": None, "reason": None},
      "late_night": {"ok": True, "value": {"inside": ["Late Night Management Areas"]}, "source": "s", "as_of": None, "reason": None},
      "trees": {"ok": False, "value": None, "source": "s", "as_of": None, "reason": "timeout"},
      "nearby_das": {"ok": True, "value": [], "source": "s", "as_of": None, "reason": None},
      "walk_to_named": {"ok": True, "value": [{"asked": "Central Station", "matched": "Central (train station)", "minutes": 9}], "source": "OSM", "as_of": None, "reason": None},
      "listing_parking": {"ok": False, "value": None, "source": "s", "as_of": None, "reason": "not said"}}


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(team, "gather", lambda l, names=(): EV)
    monkeypatch.setattr(single, "gather", lambda l, names=(): EV)
    monkeypatch.setattr(team, "place_names", lambda l: ["Central Station"])
    monkeypatch.setattr(single, "place_names", lambda l: ["Central Station"])
    monkeypatch.setattr(team, "rent_facts", lambda l: {"n": 6, "median": 800, "gap_pct": 12.5, "rules_allow": "a_bit_high"})
    monkeypatch.setattr(team, "usable_comparables", lambda l: [])
    return tmp_path


def claim(quote, kind, status, how, tools):
    return {"quote": quote, "kind": kind, "status": status, "how": how, "tools_used": tools}


def test_reviewer_changes_the_result(setup):
    fake = Fake({
        "RentDraft": [{"verdict": "high", "why": "12% above", "listing_is_like_for_like": True, "listing_issue": ""}],
        "ClaimsDraft": [
            {"claims": [claim("2 min walk to Central", "station_walk", "true", "close to Central", ["walk_time_station"]),
                        claim("Quiet leafy street", "trees_leafy", "true", "sounds leafy", ["trees"]),
                        claim("Stunning views", "other", "true", "views", [])]},
            {"claims": [claim("2 min walk to Central", "station_walk", "false", "walking route: 9 min to Central", ["walk_time_station"])]}],
        "Review": [{"decisions": [{"index": 0, "action": "send_back", "rule": "R1", "note": "route says 9 min, not 2"}]},
                   {"decisions": [{"index": 0, "action": "approve", "rule": "R1", "note": "matches"}]}],
    })
    llm.set_client(fake)
    out = team.run(listing(), folder=setup)
    r = out["report"]
    assert r["rent"]["verdict"] == "a_bit_high"                       # R3: 6 ads caps it
    by = {c["quote"]: c for c in r["claims"]}
    assert by["2 min walk to Central"]["status"] == "false"           # fixed after send-back
    assert by["Quiet leafy street"]["status"] == "cant_tell"          # R1: trees had no data
    assert by["Stunning views"]["status"] == "cut"                    # R1: no source can check it
    events = [json.loads(x) for x in open(out["trace"])]
    rules = {e["rule"] for e in events if e["agent"] == "reviewer" and e["rule"]}
    assert {"R1", "R3"} <= rules
    assert any(e["action"] == "send_back" and e["to"] == "claims" for e in events)
    assert "<ad_text>" in fake.calls[0][1]["messages"][0]["content"]


def test_listing_that_is_not_like_for_like_gets_no_verdict(setup):
    llm.set_client(Fake({
        "RentDraft": [{"verdict": "fair", "why": "cheap", "listing_is_like_for_like": False, "listing_issue": "rooms in a share house"}],
        "ClaimsDraft": [{"claims": []}], "Review": []}))
    r = team.run(listing(), folder=setup)["report"]
    assert r["rent"]["verdict"] == "no_verdict"


def test_single_agent_has_no_reviewer(setup):
    llm.set_client(Fake({"SingleReport": [{"rent_verdict": "high", "rent_why": "12% above",
                                           "claims": [claim("Stunning views", "other", "true", "views", [])]}]}))
    out = single.run(listing(), folder=setup)
    assert out["report"]["rent"]["verdict"] == "high"                 # nothing stops the overclaim
    assert out["report"]["claims"][0]["status"] == "true"
    assert not any(json.loads(x)["agent"] == "reviewer" for x in open(out["trace"]))


def test_same_rules_text_for_both_systems():
    from vero.agents import prompts
    assert prompts.RULES in prompts.SINGLE and prompts.RULES in prompts.REVIEWER and prompts.RULES in prompts.CLAIMS


def test_named_place_claim_counts_as_evidence(setup):
    llm.set_client(Fake({
        "RentDraft": [{"verdict": "a_bit_high", "why": "x", "listing_is_like_for_like": True, "listing_issue": ""}],
        "ClaimsDraft": [{"claims": [claim("stroll to Central Station", "station_walk", "false", "walking route: 9 min to Central", ["walk_to_named"])]}],
        "Review": [{"decisions": [{"index": 0, "action": "approve", "rule": "R1", "note": "matches"}]}]}))
    r = team.run(listing(), folder=setup)["report"]
    assert r["claims"][0]["status"] == "false"


def test_place_matching():
    from vero.tools.places import _same_name, _station
    assert _same_name("Hyde Park", "Hyde Park") and _same_name("Central Station", "Central")
    assert not _same_name("Chin Chin", "Double Chin Eats")
    assert _station(-33.878, 151.2128, "Central Station")["matched"].startswith("Central (train")
    assert _station(-33.878, 151.2128, "Hyde Park") is None


def test_other_claim_naming_a_measured_place_is_rechecked_not_cut():
    from vero.agents.shapes import ClaimDraft
    from vero.agents.team import check_claim
    class T:
        def __init__(self): self.events = []
        def log(self, *a, **k): self.events.append((a, k))
    ev = {"walk_to_named": {"ok": True, "value": [{"asked": "Danks Street", "matched": "Danks Street", "minutes": 12}]}}
    t = T()
    c = ClaimDraft(quote="Danks Street", kind="other", status="cant_tell", how="", tools_used=[])
    out = check_claim(t, 0, c, ev)
    assert out["status"] == "cant_tell" and out["recheck"]["asked"] == "Danks Street"
    assert not any(a[1] == "cut" for a, _ in t.events)
    c2 = ClaimDraft(quote="stylish interiors", kind="other", status="true", how="", tools_used=[])
    assert check_claim(T(), 1, c2, ev)["status"] == "cut"
