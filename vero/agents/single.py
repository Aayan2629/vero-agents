"""The baseline: one agent, one call, the same model, evidence and rules text, and no reviewer."""
from __future__ import annotations

from .. import llm
from ..evidence import gather, place_names
from ..schemas import Listing
from ..trace import Trace
from . import prompts
from .shapes import SingleReport
from .team import ad_block, evidence_block, home, rent_context


def run(l: Listing, run_no: int = 1, folder=None) -> dict:
    ev = gather(l, place_names(l))   # shared evidence first, so the run's clock measures the agents only
    t = Trace(l.id, "single", run_no, **({"folder": folder} if folder else {}))
    t.log("pipeline", "start", data={"id": l.id, "home": home(l), "rent": f"${l.rent_weekly}/wk", "system": "single"})
    facts, ctx = rent_context(l)
    d = llm.ask(t, "single", prompts.SINGLE, f"{ctx}\n\n{ad_block(l)}\n\n{evidence_block(ev)}", SingleReport, "whole report in one go")
    t.log("single", "result", f"rent {d.rent_verdict.replace('_', ' ')} · {len(d.claims)} claims")
    report = {"rent": {"verdict": d.rent_verdict, "why": d.rent_why, "n": facts["n"], "median": facts["median"],
                       "gap_pct": facts["gap_pct"], "source": "Microburbs for-rent ads"},
              "claims": [c.model_dump() | {"status_before": c.status} for c in d.claims]}
    t.log("pipeline", "report", data=report)
    return {"report": report, "trace": str(t.path)}
