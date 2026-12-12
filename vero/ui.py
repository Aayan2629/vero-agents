"""Terminal look. One colour per agent, kept the same in the web page and the video."""
from __future__ import annotations

import time

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

GOLD = "#c9a45c"
AGENT_STYLE = {
    "rent": ("Rent agent", "cyan"),
    "claims": ("Claims agent", "magenta"),
    "reviewer": ("Reviewer", GOLD),
    "single": ("Single agent", "blue"),
    "pipeline": ("Pipeline", "grey62"),
    "tools": ("Tools", "grey62"),
}
VERDICT_STYLE = {"true": "green", "false": "red", "cant_tell": "yellow", "cut": "grey50",
                 "fair": "green", "low": "green", "a_bit_high": "yellow", "high": "red",
                 "no_verdict": "grey62", "not_enough_data": "grey62"}


def agent_label(agent: str) -> Text:
    name, colour = AGENT_STYLE.get(agent, (agent, "white"))
    return Text(f"● {name:<13}", style=f"bold {colour}")


def header(title: str, subtitle: str = "") -> None:
    console.print()
    console.print(Text(" VERO Agents ", style=f"bold black on {GOLD}"), Text(f" {title}", style="bold"))
    if subtitle:
        console.print(Text(f" {subtitle}", style="grey62"))
    console.print()


def event_line(e: dict) -> None:
    line = Text()
    line.append_text(agent_label(e["agent"]))
    if e.get("to"):
        line.append(f"→ {AGENT_STYLE.get(e['to'], (e['to'],))[0]}  ", style="bold")
    if e.get("rule"):
        line.append(f"[{e['rule']}] ", style=f"bold {GOLD}")
    line.append(e.get("note", ""))
    console.print(line)


def report_panel(report: dict, footer: str = "", render: bool = True):
    body = Text()
    rent = report.get("rent", {})
    verdict = rent.get("verdict", "?")
    body.append("Rent: ", style="bold")
    body.append(verdict.replace("_", " ").upper(), style=f"bold {VERDICT_STYLE.get(verdict, 'white')}")
    if rent.get("why"):
        body.append(f"  {rent['why']}", style="grey70")
    body.append("\n")
    for c in report.get("claims", []):
        status = c.get("status", "?")
        body.append(f"  {status.replace('_', ' ').upper():<11}", style=f"bold {VERDICT_STYLE.get(status, 'white')}")
        body.append(f" \"{c.get('quote', '')}\"")
        if c.get("how"):
            body.append(f"  ({c['how']})", style="grey62")
        body.append("\n")
    if footer:
        body.append(footer, style="grey62")
    panel = Panel(body, title="Report", title_align="left", border_style=GOLD, expand=False)
    if not render:
        return panel
    console.print(panel)


def replay(events: list[dict], speed: float = 1.0, sample: bool = False) -> None:
    if sample:
        console.print(Panel("SAMPLE: a made-up run that only shows the layout. Real runs come from `vero check`.",
                            style="bold yellow", expand=False))
    from .showcase import LiveView, pipeline
    system = next((e["data"].get("system") for e in events if e["action"] == "start" and e.get("data")), "team")
    pipeline(system)
    view = LiveView(None, None)
    last_t = 0.0
    for e in events:
        if e["action"] == "report":
            continue
        pause = max(0.0, min(1.5, (e.get("t", 0) - last_t))) / max(speed, 0.1)
        time.sleep(pause)
        last_t = e.get("t", 0)
        view(e)
    final = next((e for e in reversed(events) if e["action"] == "report"), None)
    if final:
        console.print()
        changes = sum(1 for e in events if e["agent"] == "reviewer" and e["action"] in {"cut", "downgrade", "send_back", "escalate"})
        secs = events[-1].get("t", 0)
        tokens = sum(e.get("tokens") or 0 for e in events)
        report_panel(final["data"], footer=f"Reviewer changed {changes} things · {secs:.1f} s · {tokens:,} tokens")


def simple_table(title: str, columns: list[str], rows: list[list]) -> None:
    t = Table(title=title, title_justify="left", header_style=f"bold {GOLD}")
    for c in columns:
        t.add_column(c)
    for r in rows:
        t.add_row(*[str(x) for x in r])
    console.print(t)
