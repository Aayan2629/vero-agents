"""The live terminal view for `vero check` and `vero compare`: each step says who is working and why,
the facts the tools found, and every change the reviewer makes, so a viewer can follow the handoffs."""
from __future__ import annotations

import re

from rich.console import Group
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .ui import AGENT_STYLE, GOLD, console

STAGES = {
    "tools": ("Step 1", "Plain code gathers the facts: similar ads, walking routes, council maps. No AI here."),
    "rent": ("Step 2", "Compares the rent with truly similar homes and gives a verdict."),
    "claims": ("Step 3", "Copies each selling point from the ad and checks it against the facts."),
    "reviewer": ("Step 4", "Enforces the evidence rules. It can downgrade a claim, cut it, or send it back to be redone."),
    "single": ("Baseline", "One AI call does the whole job: same facts, same rules, no reviewer."),
}
RULES = {"R1": "No evidence, no claim", "R2": "Under 5 similar ads: no verdict", "R3": "5 to 7 ads: 'a bit high' at most",
         "R4": "'High' or 'low' needs 8+ ads and a gap over 8%", "R5": "Agreed rents are a guide only",
         "R6": "Compare like with like", "R7": "Sources disagree: say so", "R8": "Show the source",
         "R9": "Show both sides", "R10": "Trees and crime are info only", "R11": "Never price parking"}
CHIP = {"true": ("TRUE", "bold white on #2e7d4f"), "false": ("FALSE", "bold white on #b03a2e"),
        "cant_tell": ("CAN'T TELL", "bold black on #d8b54a"), "cut": ("CUT", "bold white on grey35"),
        "fair": ("FAIR", "bold white on #2e7d4f"), "low": ("LOW", "bold white on #2e7d4f"),
        "a_bit_high": ("A BIT HIGH", "bold black on #d8b54a"), "high": ("HIGH", "bold white on #b03a2e"),
        "no_verdict": ("NO VERDICT", "bold white on grey35"), None: ("NOT CHECKED", "grey50")}


def chip(status: str | None) -> Text:
    label, style = CHIP.get(status, (str(status).upper(), "bold"))
    return Text(f" {label} ", style=style)


def pipeline(system: str = "team") -> None:
    t = Text("  ")
    steps = ["tools", "rent", "claims", "reviewer"] if system == "team" else ["tools", "single"]
    for i, s in enumerate(steps):
        name, colour = AGENT_STYLE[s]
        t.append(f" {name} ", style=f"bold black on {colour}")
        if i < len(steps) - 1:
            t.append(" ──▶ ", style="grey50")
    t.append(" ──▶ ", style="grey50")
    t.append(" Report ", style=f"bold black on {GOLD}")
    if system == "team":
        t.append("\n  ", style="")
        t.append(" " * 44 + "◀── send back once if a check is weak", style="grey50")
    console.print(t)
    console.print()


def _fmt_places(v) -> str:
    bits = [f"{p['asked']} {p['minutes']} min" if p.get("matched") else f"{p['asked']} not found" for p in v]
    return " · ".join(bits)


def evidence_table(ev: dict, facts: dict) -> Table:
    t = Table(show_header=True, header_style="grey62", box=None, padding=(0, 2), expand=False)
    t.add_column("Fact")
    t.add_column("What the tools found")
    t.add_column("Source", style="grey50")
    gap = f"{facts['gap_pct']:+.1f}%" if facts.get("gap_pct") is not None else "n/a"
    t.add_row("Similar ads", f"{facts['n']} like-for-like ads · middle ${facts.get('median') or '—'}/wk · this ad {gap}", "Microburbs")
    get = lambda k: ev.get(k, {}).get("value") if ev.get(k, {}).get("ok") else None
    if get("walk_to_named"):
        t.add_row("Places the ad names", _fmt_places(get("walk_to_named")), "OpenStreetMap routes")
    near = [(lab, get(k)) for lab, k in (("station", "walk_time_station"), ("supermarket", "walk_time_supermarket"),
                                         ("gym", "walk_time_gym"), ("bar or cafe", "walk_time_venue"))]
    near = " · ".join(f"{lab}: {v['name']} {v['minutes']} min" for lab, v in near if v)
    if near:
        t.add_row("Nearest", near, "Overture, OpenStreetMap")
    if (v := get("late_night")):
        n = v.get("nearby", {}).get("Late Night Management Areas", 0)
        t.add_row("Late-night trading", f"{n} late-night areas within {v.get('within_m', 150)} m", "City of Sydney")
    if (v := get("trees")):
        t.add_row("Street trees", f"{v['count']} within {v['within_m']} m", "City of Sydney")
    if (v := get("nearby_das")) is not None:
        t.add_row("Building work", f"{len(v)} development applications nearby", "City of Sydney")
    if (v := get("listing_parking")):
        t.add_row("Parking", f"{v.get('parking_spaces')} space{'s' if v.get('parking_spaces') != 1 else ''} in the listing", "The ad")
    return t


class LiveView:
    """Listens to trace events and prints them as readable steps."""

    def __init__(self, ev: dict, facts: dict):
        self.ev, self.facts, self.seen, self.changes = ev, facts, set(), []
        self.shown_facts = False

    def stage(self, agent: str) -> None:
        if agent in self.seen or agent not in STAGES:
            return
        self.seen.add(agent)
        name, colour = AGENT_STYLE[agent]
        step, what = STAGES[agent]
        console.print()
        line = Text()
        line.append(f" {step} ", style="bold black on grey70")
        line.append(f" {name} ", style=f"bold black on {colour}")
        line.append(f"  {what}", style="grey62")
        console.print(line)

    def __call__(self, e: dict) -> None:
        a, act = e["agent"], e["action"]
        if act in ("start", "report"):
            return
        if a == "pipeline":
            return
        self.stage(a)
        pad = lambda r: console.print(Padding(r, (0, 0, 0, 4)))
        if act == "call":
            pad(Text(f"model call · {(e.get('ms') or 0) / 1000:.1f} s · {e.get('tokens') or 0:,} tokens", style="grey42"))
        elif a == "tools":
            if not self.shown_facts and self.ev:
                pad(evidence_table(self.ev, self.facts))
            elif not self.ev:
                pad(Text(e.get("note", ""), style="white"))
            self.shown_facts = True
        elif act == "handoff":
            to = AGENT_STYLE.get(e.get("to"), (e.get("to"),))[0]
            pad(Text.assemble(("↳ hands ", "grey50"), (e.get("note", ""), "bold"), (" to ", "grey50"), (to, f"bold {AGENT_STYLE.get(e.get('to'), ('', 'white'))[1]}")))
        elif a == "reviewer" and act in ("downgrade", "cut", "send_back", "change", "escalate"):
            self.changes.append(e)
            pad(self.catch_panel(e))
        elif a == "reviewer" and act == "approve":
            pad(Text(f"✓ report approved · {len(self.changes)} change(s) made", style=f"bold {GOLD}"))
        elif a == "rent" and act == "result":
            verdict, _, why = e.get("note", "").partition(": ")
            key = verdict.strip().replace(" ", "_")
            if key in CHIP:
                pad(Text.assemble(chip(key), ("  " + why, "grey70")))
            else:
                pad(Text(e.get("note", "")))
        elif act in ("ask",):
            return
        else:
            note = e.get("note", "")
            if note:
                pad(Text(note, style="white"))

    def catch_panel(self, e: dict) -> Panel:
        note = e.get("note", "")
        rule = e.get("rule") or ""
        title = {"cut": "Reviewer cut a claim", "send_back": "Reviewer sent work back", "downgrade": "Reviewer downgraded",
                 "change": "Reviewer changed the answer", "escalate": "Reviewer flagged a conflict"}[e["action"]]
        body = Text()
        q = re.match(r'"(.+?)": (.*)', note, re.S) or re.match(r"(Rent) (.*)", note.replace("rent ", "Rent ", 1), re.S)
        if q:
            body.append(f"“{q.group(1)}”\n" if q.group(1) != "Rent" else "Rent verdict\n", style="bold")
            rest = q.group(2)
            arrow = re.match(r"([\w ]+?) → (can't tell|no verdict|[\w ]+?)(?: · |, |: |$)(.*)", rest, re.S)
            if arrow:
                before = arrow.group(1).strip().replace(" ", "_")
                after = "cant_tell" if "can't" in arrow.group(2) else arrow.group(2).strip().replace(" ", "_")
                body.append_text(chip(before)); body.append("  →  ", style="bold"); body.append_text(chip(after))
                if arrow.group(3):
                    body.append(f"\n{arrow.group(3)}", style="grey70")
            else:
                body.append(rest, style="grey70")
        else:
            body.append(note, style="grey70")
        sub = f"{rule} · {RULES.get(rule, '')}" if rule else ""
        return Panel(body, title=f"✋ {title}", subtitle=sub, title_align="left", subtitle_align="right",
                     border_style="#d8b54a", expand=False, width=min(100, console.width - 6))


def report_card(report: dict, title: str, colour: str, stats: str) -> Panel:
    rent = report["rent"]
    rows = Table.grid(padding=(0, 1))
    rows.add_column(no_wrap=True)
    rows.add_column()
    rows.add_row(chip(rent["verdict"]), Text("Rent", style="bold"))
    for c in report["claims"]:
        rows.add_row(chip(c["status"]), Text(f"“{c['quote']}”"))
    return Panel(Group(rows, Text(""), Text(stats, style="grey50")), title=f"[bold]{title}[/]", title_align="left",
                 border_style=colour, expand=True)


def _norm(q: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", q.lower()).strip()


def pair_claims(team: list[dict], single: list[dict]) -> list[tuple[str, dict | None, dict | None]]:
    left, rows = list(single), []
    for c in team:
        q = _norm(c["quote"])
        o = next((x for x in left if _norm(x["quote"]) == q), None) or \
            next((x for x in left if q and (q in _norm(x["quote"]) or _norm(x["quote"]) in q)), None)
        if o:
            left.remove(o)
        rows.append((c["quote"], c, o))
    rows += [(o["quote"], None, o) for o in left]
    return rows


def comparison(t: dict, s: dict, t_stats: dict, s_stats: dict) -> None:
    rows = pair_claims(t["claims"], s["claims"])
    st = lambda c: c["status"] if c else None
    differ = [r for r in rows if st(r[1]) != st(r[2])]
    same = [r for r in rows if st(r[1]) == st(r[2])]
    console.print()
    console.rule(f"[bold {GOLD}]Side by side", style=GOLD)
    tb = Table(header_style=f"bold {GOLD}", show_lines=False, expand=False, box=None, padding=(0, 2))
    tb.add_column("")
    tb.add_column("Agent team", justify="center")
    tb.add_column("Single agent", justify="center")
    tb.add_row(Text("Rent verdict", style="bold"), chip(t["rent"]["verdict"]), chip(s["rent"]["verdict"]))
    if differ:
        tb.add_row(Text(f"They disagree on {len(differ)}:", style="bold #d8b54a"), "", "")
        for q, a, b in differ:
            tb.add_row(Text(f"  “{q}”"), chip(st(a)), chip(st(b)))
    if same:
        tb.add_row(Text(f"They agree on {len(same)}:", style="grey62"), "", "")
        for q, a, b in same:
            tb.add_row(Text(f"  “{q}”", style="grey62"), chip(st(a)), chip(st(b)))
    console.print(Padding(tb, (1, 0, 0, 2)))

    careful = sum(1 for _, a, b in differ if st(b) in ("true", "false") and st(a) in ("cant_tell", "cut", None))
    sc = Table(header_style="grey62", box=None, padding=(0, 3))
    sc.add_column("Cost of the run")
    sc.add_column("Agent team", justify="right")
    sc.add_column("Single agent", justify="right")
    sc.add_row("Reviewer changes", str(t_stats["changes"]), "—")
    sc.add_row("Model calls", str(t_stats["calls"]), str(s_stats["calls"]))
    sc.add_row("Tokens", f"{t_stats['tokens']:,}", f"{s_stats['tokens']:,}")
    sc.add_row("Seconds", f"{t_stats['seconds']:.1f}", f"{s_stats['seconds']:.1f}")
    console.print(Padding(sc, (1, 0, 0, 2)))
    console.print()
    if careful:
        console.print(Panel(Text(f"The agent team held back on {careful} claim{'s' if careful != 1 else ''} the single agent stated as certain without enough evidence.",
                                 style="bold"), border_style="#d8b54a", expand=False))
    elif not differ:
        console.print(Panel("Both systems reached the same answers on this listing.", border_style="grey50", expand=False))
