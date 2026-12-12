"""Score saved reports against the hand-written labels. Numbers only: nothing here quotes the ads."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from statistics import mean

from .labels import all_labels
from .paths import RUNS
from .trace import load

EVAL = RUNS / "eval"
SYSTEMS = ("team", "single")
CONFIDENT = {"true", "false"}


def norm(q: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", q.lower())).strip()


def words(q: str) -> set[str]:
    return {w for w in norm(q).split() if len(w) > 2}


def match(label_quote: str, claims: list[dict]) -> dict | None:
    """The report claim about the same words: exact, then one inside the other, then most shared words (at least half)."""
    q = norm(label_quote)
    for c in claims:
        if norm(c["quote"]) == q:
            return c
    for c in claims:
        o = norm(c["quote"])
        if q and o and (q in o or o in q):
            return c
    best, share = None, 0.0
    for c in claims:
        a, b = words(label_quote), words(c["quote"])
        s = len(a & b) / max(1, min(len(a), len(b)))
        if s > share:
            best, share = c, s
    return best if share >= 0.5 else None


def score_report(report: dict, label) -> dict:
    claims = report.get("claims", [])
    rent_ok = report["rent"]["verdict"] == label.rent_verdict
    rent_over = label.rent_verdict in ("no_verdict", "fair") and report["rent"]["verdict"] in ("high", "low", "a_bit_high")
    c = Counter()
    for lab in label.claims:
        got = match(lab.quote, claims)
        c["labelled"] += 1
        if not got:
            c["missed"] += 1
            c["right_all"] += lab.truth == "cant_tell"   # saying nothing about a claim = not vouching for it
            continue
        c["found"] += 1
        s = "cant_tell" if got["status"] == "cut" else got["status"]   # a cut claim vouches for nothing
        c["cut"] += got["status"] == "cut"
        c["right"] += s == lab.truth
        c["right_all"] += s == lab.truth
        if lab.truth == "cant_tell" and s in CONFIDENT:
            c["overclaim"] += 1          # sure of something the labeller couldn't settle
        if lab.truth in CONFIDENT and s in CONFIDENT and s != lab.truth:
            c["flipped"] += 1            # said true when false, or false when true
        if lab.truth in CONFIDENT:
            c["confident_labels"] += 1
            c["confident_right"] += s == lab.truth
    return {"rent_ok": rent_ok, "rent_over": rent_over, "rent": report["rent"]["verdict"], **c}


def run_cost(trace_path) -> dict:
    ev = load(trace_path)
    calls = [e for e in ev if e["action"] == "call"]
    changes = [e for e in ev if e["agent"] == "reviewer" and e["action"] in ("downgrade", "send_back", "cut", "change")]
    return {"calls": len(calls), "tokens": sum(e.get("tokens") or 0 for e in calls),
            "seconds": ev[-1]["t"] if ev else 0, "reviewer_changes": len(changes)}


def collect(split: str = "test", by: str = "aayan") -> dict:
    labels = {k: v[by] for k, v in all_labels().items() if by in v}
    rows = defaultdict(list)   # system -> list of per-run scores
    for f in sorted((EVAL / split).glob("*.report.json")):
        lid, system, run = f.name.split(".")[0].split("-")
        if lid not in labels:
            continue
        r = json.loads(f.read_text())
        trace = f.with_name(f.name.replace(".report.json", ".jsonl"))
        rows[system].append({"id": lid, "run": int(run), **score_report(r, labels[lid]),
                             **(run_cost(trace) if trace.exists() else {})})
    return rows


def summary(rows: dict) -> dict:
    out = {}
    for system, rs in rows.items():
        tot = Counter()
        for r in rs:
            tot.update({k: v for k, v in r.items() if isinstance(v, (int, bool)) and k != "run"})
        by_listing = defaultdict(list)
        for r in rs:
            by_listing[r["id"]].append(r["rent"])
        stable = [len(set(v)) == 1 for v in by_listing.values() if len(v) > 1]
        n = len(rs) or 1
        out[system] = {
            "runs": len(rs), "listings": len(by_listing),
            "rent_accuracy": tot["rent_ok"] / n,
            "rent_overclaims": tot["rent_over"] / n,
            "claim_accuracy": tot["right"] / max(1, tot["found"]),
            "claim_accuracy_all": tot["right_all"] / max(1, tot["labelled"]),
            "claims_found": tot["found"] / max(1, tot["labelled"]),
            "overclaim_rate": tot["overclaim"] / max(1, tot["found"]),
            "flipped_rate": tot["flipped"] / max(1, tot["found"]),
            "confident_accuracy": tot["confident_right"] / max(1, tot["confident_labels"]),
            "rent_same_every_run": (sum(stable) / len(stable)) if stable else None,
            "calls_per_listing": mean(r.get("calls", 0) for r in rs) if rs else 0,
            "tokens_per_listing": mean(r.get("tokens", 0) for r in rs) if rs else 0,
            "seconds_per_listing": mean(r.get("seconds", 0) for r in rs) if rs else 0,
            "reviewer_changes_per_listing": mean(r.get("reviewer_changes", 0) for r in rs) if rs else 0,
        }
    return out


def breakdown(split: str = "test", by: str = "aayan") -> dict:
    """What the reviewer did, by rule, and whether each change agreed with the label. Numbers only."""
    labels = {k: v[by] for k, v in all_labels().items() if by in v}
    rules, verdicts = Counter(), Counter()
    for f in sorted((EVAL / split).glob("*-team-*.report.json")):
        lid = f.name.split("-")[0]
        if lid not in labels:
            continue
        report = json.loads(f.read_text())
        trace = f.with_name(f.name.replace(".report.json", ".jsonl"))
        if trace.exists():
            for e in load(trace):
                if e["agent"] == "reviewer" and e["action"] in ("downgrade", "cut", "send_back", "change"):
                    rules[f"{e['action']} {e.get('rule') or ''}".strip()] += 1
        for lab in labels[lid].claims:
            got = match(lab.quote, report["claims"])
            if not got or got.get("status_before") == got["status"] and got["status"] != "cut":
                continue
            # a claim the reviewer changed or cut: was the final answer closer to the label?
            before, after = got.get("status_before"), "cant_tell" if got["status"] == "cut" else got["status"]
            verdicts["helped" if after == lab.truth and before != lab.truth else
                     "hurt" if before == lab.truth and after != lab.truth else "no difference"] += 1
    return {"reviewer_actions": dict(rules.most_common()), "changed_claims_vs_label": dict(verdicts)}
