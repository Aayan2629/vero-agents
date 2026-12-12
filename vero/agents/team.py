"""The agent team: rent and claims agents draft, the reviewer checks, and a claim can be sent back once.

Hard rules run as code (R1, R2 to R4, R6), so the reviewer's changes are exact and traceable.
The reviewer's model step only judges what code can't: does the 'how' match the evidence?
"""
from __future__ import annotations

import json

from .. import llm
from ..evidence import KIND_TOOLS, for_kind, gather, place_names
from ..rules import rent_facts, usable_comparables
from ..schemas import Listing
from ..tools import agreed_rent
from ..trace import Trace
from . import prompts
from .shapes import ClaimDraft, ClaimsDraft, RentDraft, Review

SEND_BACKS = 1


def home(l: Listing) -> str:
    return f"{l.beds}-bed {l.type}, {l.address}, {l.suburb} NSW {l.postcode}"


def rent_context(l: Listing) -> tuple[dict, str]:
    facts = rent_facts(l)
    comps = usable_comparables(l)
    agreed = agreed_rent(l.postcode, l.type, l.beds)
    ctx = {"listing": {"home": home(l), "rent_weekly": l.rent_weekly, "baths": l.baths, "parking": l.parking},
           "like_for_like_ads": {"count": facts["n"], "median_weekly": facts["median"], "gap_pct": facts["gap_pct"],
                                 "examples": [{k: c.get(k) for k in ("address", "rent_weekly", "seen")} for c in comps[:8]],
                                 "source": "Microburbs for-rent ads, filtered by code (R6)"},
           "agreed_rents": agreed.model_dump(),
           "strongest_verdict_rules_allow": facts["rules_allow"]}
    return facts, json.dumps(ctx, default=str)


def ad_block(l: Listing) -> str:
    return f"<ad_text>\n{l.ad_text}\n</ad_text>"


def evidence_block(ev: dict) -> str:
    return "<evidence>\n" + json.dumps(ev, default=str) + "\n</evidence>"


def rent_agent(t: Trace, l: Listing) -> tuple[RentDraft, dict]:
    facts, ctx = rent_context(l)
    t.log("rent", "start", f"{facts['n']} like-for-like ads after the R6 filter", data=facts)
    d = llm.ask(t, "rent", prompts.RENT, f"{ctx}\n\n{ad_block(l)}", RentDraft, "rent verdict")
    t.log("rent", "result", f"{d.verdict.replace('_', ' ')}: {d.why}" + ("" if d.listing_is_like_for_like else f" · listing issue: {d.listing_issue}"),
          data=d.model_dump())
    return d, facts


def claims_agent(t: Trace, l: Listing, ev: dict, fix: list[dict] | None = None) -> ClaimsDraft:
    if fix:
        prompt = (f"{ad_block(l)}\n\n{evidence_block(ev)}\n\nThe reviewer sent these claims back. Fix each one and "
                  f"return only the fixed claims, in the same order:\n{json.dumps(fix)}")
        d = llm.ask(t, "claims", prompts.CLAIMS, prompt, ClaimsDraft, "fixing claims sent back")
        t.log("claims", "result", f"fixed {len(d.claims)} claims", data=d.model_dump())
        return d
    d = llm.ask(t, "claims", prompts.CLAIMS, f"{ad_block(l)}\n\n{evidence_block(ev)}", ClaimsDraft, "find and check claims")
    t.log("claims", "result", f"found {len(d.claims)} checkable claims", data=d.model_dump())
    return d


def check_rent(t: Trace, d: RentDraft, facts: dict) -> dict:
    """R2 to R4 and R6 in code. The verdict ends as exactly what the rules allow."""
    verdict, why = d.verdict, d.why
    if not d.listing_is_like_for_like:
        if verdict != "no_verdict":
            t.log("reviewer", "downgrade", f"rent {verdict.replace('_', ' ')} → no verdict: {d.listing_issue}", rule="R6")
        verdict, why = "no_verdict", f"Not a like-for-like lease ({d.listing_issue}), so no rent verdict."
    elif verdict != facts["rules_allow"]:
        allow = facts["rules_allow"]
        rule = "R2" if allow == "no_verdict" else "R3" if facts["n"] < 8 else "R4"
        t.log("reviewer", "downgrade" if allow in ("no_verdict", "a_bit_high", "fair") else "change",
              f"rent {verdict.replace('_', ' ')} → {allow.replace('_', ' ')} ({facts['n']} ads, gap {facts['gap_pct']}%)", rule=rule)
        verdict = allow
        why = (f"Only {facts['n']} like-for-like ads, too few for a verdict." if allow == "no_verdict" else
               f"{facts['gap_pct']:+.1f}% against the middle of {facts['n']} like-for-like ads (${facts['median']}/wk).")
    return {"verdict": verdict, "why": why, "n": facts["n"], "median": facts["median"], "gap_pct": facts["gap_pct"],
            "source": "Microburbs for-rent ads"}


def named_place_in(quote: str, ev: dict) -> dict | None:
    """A walk_to_named entry whose place the quote names, if any."""
    entry = ev.get("walk_to_named", {})
    if not entry.get("ok"):
        return None
    q = " ".join(quote.lower().split())
    for p in entry.get("value") or []:
        if p.get("matched") and p["asked"].lower() in q:
            return p
    return None


def check_claim(t: Trace, i: int, c: ClaimDraft, ev: dict) -> dict:
    """R1 in code: true or false only when a matching evidence entry exists and has data."""
    out = c.model_dump() | {"status_before": c.status}
    allowed = KIND_TOOLS.get(c.kind, [])
    good = [n for n in c.tools_used if n in allowed and ev.get(n, {}).get("ok")]
    if not allowed:
        place = named_place_in(c.quote, ev)
        if place:
            # Filed under 'other', but the quote names a place we measured: recheck it instead of cutting (v3)
            return out | {"recheck": place}
        t.log("reviewer", "cut", f"\"{c.quote}\": no data source can check this", rule="R1")
        return out | {"status": "cut", "how": "no data source for this", "tools_used": []}
    if c.status != "cant_tell" and not good:
        t.log("reviewer", "downgrade", f"\"{c.quote}\": {c.status} → can't tell, cites no evidence with data", rule="R1")
        return out | {"status": "cant_tell", "how": "no evidence with data for this", "tools_used": good}
    return out | {"tools_used": good or c.tools_used}


def _claim_for(d, claims: list[dict]) -> int | None:
    """Match a reviewer decision to its claim by the quote it copied, falling back to the index."""
    norm = lambda s: " ".join(s.lower().split()).strip(" .,;\"'“”")
    if d.quote:
        hits = [i for i, c in enumerate(claims) if norm(c["quote"]) == norm(d.quote)]
        if hits:
            return d.index if d.index in hits else hits[0]
    return d.index if 0 <= d.index < len(claims) else None


def review(t: Trace, l: Listing, claims: list[dict], ev: dict, final: bool) -> Review:
    open_ = [(i, c) for i, c in enumerate(claims) if c["status"] in ("true", "false")]
    if not open_:
        return Review(decisions=[])
    payload = [{"index": i, **{k: c[k] for k in ("quote", "kind", "status", "how", "tools_used")},
                "evidence": for_kind(ev, c["kind"])} for i, c in open_]
    extra = "\nThis is the last pass: use approve or downgrade only." if final else ""
    return llm.ask(t, "reviewer", prompts.REVIEWER + extra, f"{ad_block(l)}\n\n<claims>\n{json.dumps(payload, default=str)}\n</claims>",
                   Review, "final review" if final else "review claims")


def run(l: Listing, run_no: int = 1, folder=None) -> dict:
    ev = gather(l, place_names(l))   # shared evidence first, so the run's clock measures the agents only
    t = Trace(l.id, "team", run_no, **({"folder": folder} if folder else {}))
    t.log("pipeline", "start", data={"id": l.id, "home": home(l), "rent": f"${l.rent_weekly}/wk", "system": "team"})
    t.log("tools", "result", f"evidence ready: {sum(v['ok'] for v in ev.values())} of {len(ev)} tools have data",
          data={k: v["ok"] for k, v in ev.items()})

    rent_draft, facts = rent_agent(t, l)
    t.log("rent", "handoff", "verdict draft", to="reviewer")
    rent = check_rent(t, rent_draft, facts)

    draft = claims_agent(t, l, ev)
    t.log("claims", "handoff", f"{len(draft.claims)} claims", to="reviewer")
    claims = [check_claim(t, i, c, ev) for i, c in enumerate(draft.claims)]

    for round_ in range(SEND_BACKS + 1):
        final = round_ == SEND_BACKS
        back = []
        if round_ == 0:   # claims filed under 'other' that name a measured place go back first (v3)
            for i, c in enumerate(claims):
                p = c.pop("recheck", None)
                if p:
                    note = (f"This quote names {p['asked']}, which has a walk_to_named entry ({p['minutes']} min). "
                            "Judge it as named_place_walk with that entry.")
                    t.log("reviewer", "send_back", f"\"{c['quote']}\": {note}", to="claims", rule="R1")
                    back.append((i, {k: c[k] for k in ("quote", "kind", "status", "how")} | {"reviewer_note": note}))
        queued = {i for i, _ in back}
        r = review(t, l, claims, ev, final)
        for d in r.decisions:
            i = _claim_for(d, claims)
            if i is None or i in queued:
                continue
            d.index = i
            c = claims[i]
            if d.action == "downgrade" or (d.action == "send_back" and final):
                t.log("reviewer", "downgrade", f"\"{c['quote']}\": {c['status']} → can't tell · {d.note}", rule=d.rule)
                c.update(status="cant_tell", how=f"{c['how']} (reviewer: {d.note})")
            elif d.action == "send_back":
                t.log("reviewer", "send_back", f"\"{c['quote']}\": {d.note}", to="claims", rule=d.rule)
                back.append((d.index, {k: c[k] for k in ("quote", "kind", "status", "how")} | {"reviewer_note": d.note}))
        if not back:
            break
        fixed = claims_agent(t, l, ev, [b for _, b in back])
        t.log("claims", "handoff", f"{len(fixed.claims)} fixed claims", to="reviewer")
        for (i, _), c in zip(back, fixed.claims):
            checked = check_claim(t, i, c, ev)
            if checked["status"] != claims[i]["status"]:
                t.log("reviewer", "change", f"\"{claims[i]['quote']}\": {claims[i]['status']} → {checked['status']} after send-back", rule="R1")
            claims[i] = checked | {"status_before": claims[i]["status_before"]}

    t.log("reviewer", "approve", "report approved")
    report = {"rent": rent, "claims": [{k: c[k] for k in ("quote", "kind", "status", "how", "tools_used", "status_before")} for c in claims]}
    t.log("pipeline", "report", data=report)
    return {"report": report, "trace": str(t.path)}
