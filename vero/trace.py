"""The handoff log: one JSON line per step. The terminal, web page and results all read these files."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .paths import RUNS


LISTENERS: list = []   # the terminal adds a printer here so steps show as they happen


class Trace:
    def __init__(self, listing_id: str, system: str, run: int = 1, folder: Path = RUNS):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / f"{listing_id}-{system}-{run}.jsonl"
        self.path.write_text("")
        self.step = 0
        self.started = time.time()

    def log(self, agent: str, action: str, note: str = "", *, to: str | None = None,
            rule: str | None = None, data: Any = None, ms: int | None = None, tokens: int | None = None) -> dict:
        self.step += 1
        event = {"step": self.step, "agent": agent, "action": action, "to": to, "rule": rule,
                 "note": note, "data": data, "ms": ms, "tokens": tokens,
                 "t": round(time.time() - self.started, 2)}
        with self.path.open("a") as f:
            f.write(json.dumps(event) + "\n")
        for listen in LISTENERS:
            listen(event)
        return event


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def find_trace(name: str) -> Path:
    """Accept a path, a file name, or a listing id like L07 (newest team run wins)."""
    p = Path(name)
    if p.exists():
        return p
    hits = sorted(RUNS.rglob(f"{name}*.jsonl")) or sorted(RUNS.rglob(f"*{name}*.jsonl"))
    if not hits:
        raise FileNotFoundError(f"No saved run matching '{name}' in runs/")
    team = [h for h in hits if "-team-" in h.name]
    return (team or hits)[-1]
