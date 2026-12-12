"""The `vero` terminal app."""
from __future__ import annotations

import json
import os
import random
import re
import shutil
from datetime import date
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.prompt import Prompt

from . import llm, tools
from .data import list_listings, load_listing, next_id, save_listing
from .paths import DEV, INBOX, PRIVATE, ROOT, RUNS, TEST
from .schemas import Comparable, Listing
from .tools.geo import geocode
from .tools.microburbs import fetch_comparables, microburbs_name
from .labels import ClaimLabel, Label, all_labels, label_path, save_label
from .rules import VERDICTS, rent_facts
from .trace import find_trace, load
from .ui import GOLD, console, header, replay as replay_ui, simple_table

load_dotenv(ROOT / ".env")
app = typer.Typer(help="VERO Agents: three AI agents that fact-check Sydney rental ads.", no_args_is_help=True,
                  add_completion=False, rich_markup_mode="rich")
TYPES = ["unit", "house", "townhouse", "studio"]


def _clean_suburb(text: str) -> str:
    """'glebe nsw 2037' -> 'Glebe'. People paste the suburb line straight from the ad."""
    s = re.sub(r"[,\s]+(nsw|new south wales)\b.*$", "", text.strip(), flags=re.I)
    s = re.sub(r"\s+\d{4}$", "", s).strip()
    return s.title() if s.islower() or s.isupper() else s


def _read_block(prompt: str) -> str:
    console.print(f"[bold]{prompt}[/] [grey62](paste it, then type END on its own line)[/]")
    lines = []
    while (line := input()).strip() != "END":
        lines.append(line)
    return "\n".join(lines).strip()


@app.command()
def listings():
    """Count listings in each folder. Test listings stay closed: only the count is shown."""
    header("Listings")
    rows = []
    for split, folder in (("inbox", INBOX), ("dev", DEV)):
        for l in list_listings(split):
            rows.append([l.id, split, f"{l.beds}-bed {l.type}", l.suburb, f"${l.rent_weekly}", len(l.comparables),
                         "yes" if l.lat else "no"])
    if rows:
        simple_table("Inbox and dev", ["ID", "Folder", "Home", "Suburb", "Rent/wk", "Similar ads", "On map"], rows)
    n_test = len(list(TEST.glob("*.json")))
    console.print(f"\nInbox {len(list(INBOX.glob('*.json')))} · Dev {len(list(DEV.glob('*.json')))} · "
                  f"Test [bold]{n_test}[/] [grey62](locked)[/] · Goal: 40 collected, 10 dev, 30 test")


@app.command("add")
def add_listing(file: str = typer.Option(None, help="Import a listing JSON instead of typing it in")):
    """Add a listing to data/inbox, step by step. The original ad text is kept in data/private only."""
    header("Add a listing", "Copy the details from the ad. Leave a field blank if the ad doesn't say.")
    if file:
        listing = Listing.model_validate_json(open(file).read())
    else:
        address = typer.prompt("Street address (e.g. 12/40 King St)")
        suburb = _clean_suburb(typer.prompt("Suburb"))
        postcode = typer.prompt("Postcode").strip()
        home_type = Prompt.ask("Type", choices=TYPES, default="unit", console=console)
        beds = typer.prompt("Bedrooms", type=int)
        baths = typer.prompt("Bathrooms", type=int, default=1)
        parking = typer.prompt("Parking spaces", type=int, default=0)
        rent = typer.prompt("Weekly rent ($)", type=int)
        seen = typer.prompt("Date seen", default=date.today().isoformat())
        ad_text = _read_block("Ad text")
        comps = []
        if not microburbs_name(suburb) or not os.environ.get("MICROBURBS_KEY"):
            why = "isn't in Microburbs' area" if not microburbs_name(suburb) else "has no MICROBURBS_KEY in .env"
            console.print(f"\n[bold]Similar ads[/] [grey62]This listing {why}, so type them in. Same area, ideally "
                          "same type and bedrooms. Add 5 to 12 if you can.[/]")
        while not (microburbs_name(suburb) and os.environ.get("MICROBURBS_KEY")) and typer.confirm("Add a similar ad?", default=not comps):
            comps.append(Comparable(
                address=typer.prompt("  Address"),
                rent_weekly=typer.prompt("  Weekly rent ($)", type=int),
                beds=typer.prompt("  Bedrooms", type=int, default=beds),
                type=Prompt.ask("  Type", choices=TYPES, default=home_type, console=console),
                seen=typer.prompt("  Date listed or seen", default=seen),
                furnished=typer.confirm("  Furnished?", default=False),
                short_stay=typer.confirm("  Short stay (under 6 months)?", default=False),
            ))
        listing = Listing(id=next_id(), address=address, suburb=suburb, postcode=postcode, type=home_type,
                          beds=beds, baths=baths, parking=parking, rent_weekly=rent, seen=seen,
                          ad_text=ad_text, comparables=comps)
    if listing.lat is None:
        with console.status("Finding it on the map (OpenStreetMap)..."):
            failed = False
            try:
                pos = geocode(f"{listing.address}, {listing.suburb} {listing.state} {listing.postcode}")
            except Exception as e:  # network trouble shouldn't lose the typing
                pos, failed = None, True
                console.print(f"[yellow]Map lookup failed: {e}[/]")
        if pos and pos["exact"]:
            listing.lat, listing.lng = pos["lat"], pos["lng"]
            console.print(f"Map position: {listing.lat:.5f}, {listing.lng:.5f}  "
                          f"[grey62]check: https://www.openstreetmap.org/?mlat={listing.lat}&mlon={listing.lng}#map=18/{listing.lat}/{listing.lng}[/]")
        elif not file:
            why = ("the map service didn't answer" if failed else
                   "only the street matched, not the house number" if pos else "the address wasn't found")
            console.print(f"[yellow]The map lookup is unsure ({why}). Walk times would be wrong.[/]")
            typed = typer.prompt("Paste the position from Google Maps as 'lat, lng' (right-click the home), or leave blank",
                                 default="", show_default=False)
            if m := re.match(r"\s*(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)", typed):
                listing.lat, listing.lng = float(m[1]), float(m[2])
        if listing.lat is None:
            console.print("[yellow]No map position saved. Walk-time checks will say 'can't tell' until lat/lng is added.[/]")
    if not listing.comparables:
        _pull_comps(listing)
    PRIVATE.mkdir(exist_ok=True)
    (PRIVATE / f"{listing.id}-original.txt").write_text(listing.ad_text + "\n")
    path = save_listing(listing, "inbox")
    console.print(f"\n[bold {GOLD}]Saved {listing.id}[/] → {path.relative_to(ROOT)}")


def _pull_comps(listing: Listing, refresh: bool = False) -> bool:
    """Fill listing.comparables from Microburbs. Says why when it can't."""
    with console.status(f"Getting similar ads in {listing.suburb} from Microburbs..."):
        r = fetch_comparables(listing, refresh)
    if not r.ok:
        console.print(f"[yellow]No similar ads from Microburbs: {r.reason}.[/]")
        return False
    comps = r.value["comparables"]
    listing.comparables, listing.comparables_as_of = comps, r.value["as_of"]
    like = sum(1 for c in comps if c.type == listing.type)
    console.print(f"Similar ads: [bold]{len(comps)}[/] {listing.beds}-bed ads in {listing.suburb} "
                  f"({like} also a {listing.type}), out of {r.value['suburb_ads']} rental ads. "
                  f"[grey62]Microburbs snapshot up to {r.value['as_of']}.[/]")
    if like < 5:
        console.print("[grey62]Fewer than 5 like-for-like: the reviewer should refuse a rent verdict here (rule R2). "
                      "That's a useful test case, keep it.[/]")
    return True


@app.command()
def comps(listing_id: str, refresh: bool = typer.Option(False, help="Ask Microburbs again instead of using today's cache")):
    """Pull (or re-pull) a listing's similar ads from Microburbs and save them into the listing."""
    split_name, l = load_listing(listing_id)
    if split_name == "test":
        raise typer.Exit(console.print("[red]Test listings are frozen. Their similar ads were saved when collected.[/]") or 1)
    header(f"{l.id} · {l.beds}-bed {l.type}, {l.suburb}", "Similar ads from Microburbs")
    if _pull_comps(l, refresh):
        save_listing(l, split_name)
        rows = [[c.address, f"${c.rent_weekly}", c.type, c.seen or "no date", f"{c.distance_m} m" if c.distance_m is not None else "?",
                 c.parking if c.parking is not None else "?"] for c in l.comparables[:12]]
        simple_table("Nearest 12", ["Address", "Rent/wk", "Type", "Listed", "Away", "Parking"], rows)


@app.command()
def split(seed: int = typer.Option(2026, help="Random seed, so the split can be repeated"),
          dev: int = typer.Option(10, help="How many listings go to dev"),
          force: bool = typer.Option(False, help="Split even with fewer than 40 listings")):
    """Move the inbox into dev (10, for building) and test (the rest, locked). Do this once."""
    files = sorted(INBOX.glob("*.json"))
    if list(TEST.glob("*.json")):
        raise typer.Exit(console.print("[red]Test already has listings. The split happens once.[/]") or 1)
    if len(files) < 40 and not force:
        raise typer.Exit(console.print(f"[yellow]Only {len(files)} listings in the inbox. Collect 40, or use --force.[/]") or 1)
    random.Random(seed).shuffle(files)
    for i, f in enumerate(files):
        shutil.move(str(f), str((DEV if i < dev else TEST) / f.name))
    console.print(f"[bold {GOLD}]Done.[/] Dev {min(dev, len(files))} · Test {max(0, len(files) - dev)} (seed {seed}). "
                  "Don't open the test listings until the final run.")


@app.command("tools")
def run_tools(listing_id: str, unlock_test: bool = typer.Option(False, help="Allow a test listing (only for the final run)")):
    """Run every plain-code tool on one listing and show what each one returns."""
    split_name, l = load_listing(listing_id)
    if split_name == "test" and not unlock_test:
        raise typer.Exit(console.print("[red]That's a locked test listing. Use a dev or inbox listing.[/]") or 1)
    header(f"{l.id} · {l.beds}-bed {l.type}, {l.suburb} NSW {l.postcode} · ${l.rent_weekly}/wk", f"Tools only, no AI · {split_name}")
    comps = tools.find_comparables(l)
    usable = [c["rent_weekly"] for c in (comps.value or []) if c["same_type_and_beds"] and not c["too_old"]
              and not c["furnished"] and not c["short_stay"]]
    results = {
        "agreed_rent": tools.agreed_rent(l.postcode, l.type, l.beds),
        "find_comparables": comps,
        "rent_gap": tools.rent_gap(l.rent_weekly, usable),
        "walk_time (station)": tools.walk_time(l.lat, l.lng, "station"),
        "walk_time (supermarket)": tools.walk_time(l.lat, l.lng, "supermarket"),
        "nearby_das": tools.nearby_das(l.lat, l.lng),
        "late_night": tools.late_night(l.lat, l.lng),
        "trees": tools.trees(l.lat, l.lng),
    }
    rows = []
    for name, r in results.items():
        if r.ok:
            rows.append([name, f"[green]{_summary(name, r.value)}[/]", r.source + (f" · {r.as_of}" if r.as_of else "")])
        else:
            rows.append([name, f"[yellow]none: {r.reason}[/]", r.source])
    simple_table("Tool results", ["Tool", "Result", "Source"], rows)


@app.command()
def label(listing_id: str, by: str = typer.Option(..., "--by", help="Your name, e.g. aayan. Two people label the same 10 to check agreement"),
          redo: bool = typer.Option(False, help="Overwrite your earlier label")):
    """Write the right answer for one listing: the rent verdict and each claim in the ad. [Day 2]

    Do this BEFORE any agent runs on the listing. Check claims yourself (Google Maps walking times,
    council maps, Street View). The tool results shown are a starting point, not the answer."""
    split_name, l = load_listing(listing_id)
    by = by.strip().lower()
    if label_path(l.id, by).exists() and not redo:
        raise typer.Exit(console.print(f"[yellow]{by} already labelled {l.id}. Use --redo to replace it.[/]") or 1)
    header(f"Label {l.id} · {l.beds}-bed {l.type}, {l.address}, {l.suburb} · ${l.rent_weekly}/wk", f"{split_name} · labelling as {by}")
    console.print(l.ad_text, style="grey85", highlight=False)
    if l.source_url:
        console.print(f"\n[grey62]Ad: {l.source_url}[/]")
    f = rent_facts(l)
    agreed = tools.agreed_rent(l.postcode, l.type, l.beds)
    console.print(f"\n[bold]Rent facts[/] {f['n']} like-for-like ads"
                  + (f", middle ${f['median']}, this ad {f['gap_pct']:+}%" if f["median"] else "")
                  + (f" · agreed rents in {l.postcode}: ${agreed.value['median']} median (guide only)" if agreed.ok else ""))
    console.print(f"[bold]The rules allow at most:[/] [{GOLD}]{f['rules_allow']}[/]  "
                  "[grey62](under 5 ads: no_verdict · 5-7: a_bit_high at most · high: 8+ ads and >8% · low: 8+ ads and <-8%)[/]")
    if l.lat is not None:
        console.print(f"[grey62]Map: https://www.google.com/maps/search/?api=1&query={l.lat},{l.lng}[/]")
    verdict = Prompt.ask("\nRent verdict", choices=VERDICTS, default=f["rules_allow"], console=console)
    basis = typer.prompt("Why (one line)", default=f"{f['n']} like-for-like ads, gap {f['gap_pct']}%" if f["median"] else "fewer than 5 like-for-like ads")
    claims = []
    console.print("\n[bold]Claims[/] [grey62]Copy each checkable claim from the ad (walk times, 'quiet', 'close to station', "
                  "'parking included', 'renovated'...). Leave blank to finish.[/]")
    while quote := typer.prompt("  Claim (words from the ad)", default="", show_default=False).strip():
        if " ".join(quote.lower().split()) not in " ".join(l.ad_text.lower().split()):
            console.print("  [yellow]Those exact words aren't in the ad. Copy them from the text above.[/]")
            continue
        truth = Prompt.ask("  True?", choices=["true", "false", "cant_tell"], console=console)
        how = typer.prompt("  How you checked")
        claims.append(ClaimLabel(quote=quote, truth=truth, how=how))
    notes = typer.prompt("Notes (optional)", default="", show_default=False)
    p = save_label(Label(id=l.id, by=by, rent_verdict=verdict, rent_basis=basis, claims=claims, notes=notes))
    console.print(f"\n[bold {GOLD}]Saved[/] {p.relative_to(ROOT)} · {len(claims)} claims")


@app.command("label-web")
def label_web(port: int = typer.Option(8765), prep: bool = typer.Option(True, help="Pick out phrases for any test ad that doesn't have them yet")):
    """Open the fast labelling page in your browser: pre-picked phrases, walking-route links, one click each."""
    import threading, webbrowser
    import uvicorn
    from .label_prep import prep_all
    from .label_web import app as web
    if prep:
        with console.status("[grey62]Picking out phrases in the test ads (first time only)…[/]"):
            prep_all("test")
    url = f"http://127.0.0.1:{port}"
    console.print(f"[bold {GOLD}]Labelling page:[/] {url}  [grey62](Ctrl+C here to stop)[/]")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(web, host="127.0.0.1", port=port, log_level="warning")


@app.command()
def labels():
    """How many test listings are labelled, and how often two labellers agreed."""
    header("Labels", "Goal: all 30 test listings labelled before any agent runs on them")
    test_ids = sorted(p.stem for p in TEST.glob("*.json"))
    labs = all_labels()
    done = [i for i in test_ids if i in labs]
    console.print(f"Test listings labelled: [bold]{len(done)}[/] of {len(test_ids)}")
    if missing := [i for i in test_ids if i not in labs]:
        console.print(f"[grey62]Still to do: {' '.join(missing)}[/]")
    pairs = [(i, list(v.values())) for i, v in labs.items() if len(v) >= 2]
    if pairs:
        same = sum(1 for _, (a, b, *_) in pairs if a.rent_verdict == b.rent_verdict)
        console.print(f"Double-labelled: {len(pairs)} · rent verdicts agree on {same} of {len(pairs)}")
        rows = [[i, a.by, a.rent_verdict, b.by, b.rent_verdict, "yes" if a.rent_verdict == b.rent_verdict else "[red]no[/]"]
                for i, (a, b, *_) in pairs]
        simple_table("Agreement", ["ID", "Labeller", "Verdict", "Labeller", "Verdict", "Same"], rows)


def _summary(name: str, v) -> str:
    if name == "agreed_rent":
        return f"${v['median']}/wk median (middle half ${v['p25']} to ${v['p75']}), {v['bonds']} bonds"
    if name == "find_comparables":
        ok = sum(1 for c in v if c["same_type_and_beds"] and not c["too_old"] and not c["furnished"] and not c["short_stay"])
        return f"{len(v)} similar ads, {ok} like-for-like and under 60 days"
    if name == "rent_gap":
        return f"{v['gap_pct']:+}% vs ${v['median']} middle of {v['n']} ads"
    if name.startswith("walk_time"):
        return f"{v['name']}: {v['minutes']} min, {v['metres']} m" + ("" if v["method"].startswith("walking route") else " (estimate)")
    if name == "nearby_das":
        return f"{len(v)} within 300 m" + (f", nearest: {v[0]['kinds'][:40]} at {v[0]['address']} ({v[0]['distance_m']} m)" if v else "")
    if name == "late_night":
        bits = [f"inside: {', '.join(v['inside'])}" if v["inside"] else "not inside an area",
                f"{sum(v['nearby'].values())} area(s) within {v['within_m']} m" if v["nearby"] else "",
                f"{v['main_street_segments_within_100m']} main-street segment(s) within 100 m" if v["main_street_segments_within_100m"] else ""]
        return "; ".join(b for b in bits if b)
    if name == "trees":
        return f"{v['count']} street trees within {v['within_m']} m" + (f" ({', '.join(v['kinds'])}; about {v['median_height_m']} m tall)" if v["count"] else "")
    if isinstance(v, list):
        return f"{len(v)} found"
    return json.dumps(v)[:120]


@app.command()
def replay(name: str = typer.Argument("sample", help="Listing id, file name or path of a saved run"),
           speed: float = typer.Option(1.0, help="2 = twice as fast")):
    """Play a saved run step by step. Needs no API key and no internet."""
    path = find_trace(name)
    events = load(path)
    meta = next((e for e in events if e["action"] == "start"), {})
    d = meta.get("data") or {}
    header(f"{d.get('id', path.stem)} · {d.get('home', '')} · {d.get('rent', '')}", f"Replaying {path.relative_to(ROOT)}")
    replay_ui([e for e in events if e["action"] != "start"], speed, sample=bool(d.get("sample")))


def _soon(day: str, what: str):
    console.print(f"[yellow]Not built yet.[/] {what} arrives on {day} (see the build guide).")


def _unlocked(listing_id: str, unlock_test: bool) -> Listing:
    split_name, l = load_listing(listing_id)
    if split_name == "test" and not unlock_test:
        raise typer.Exit(console.print("[red]That's a locked test listing. Use a dev listing, or --unlock-test for the final run.[/]") or 1)
    return l


def _live_run(listing_id: str, system: str, unlock_test: bool, view=None) -> dict:
    from . import trace as trace_mod
    from .agents import single, team
    l = _unlocked(listing_id, unlock_test)
    show = view or (lambda e: None)
    trace_mod.LISTENERS.append(show)
    try:
        with console.status(f"[grey62]{'Agent team' if system == 'team' else 'Single agent'} working on {l.id}…[/]", spinner="dots"):
            out = (team if system == "team" else single).run(l)
    except Exception as e:  # noqa: BLE001 - show any API or data problem plainly
        raise typer.Exit(console.print(f"[red]Run stopped:[/] {type(e).__name__}: {e}") or 1)
    finally:
        trace_mod.LISTENERS.remove(show)
    return out


def _stats(path: str) -> dict:
    events = load(Path(path))
    return {"changes": sum(1 for e in events if e["agent"] == "reviewer" and e["action"] in {"cut", "downgrade", "change", "send_back", "escalate"}),
            "tokens": sum(e.get("tokens") or 0 for e in events), "calls": sum(1 for e in events if e["action"] == "call"),
            "seconds": events[-1]["t"] if events else 0.0, "path": str(Path(path).relative_to(ROOT))}


def _footer(path: str) -> str:
    s = _stats(path)
    who = f"Reviewer changed {s['changes']} things · " if "-team-" in path else ""
    return f"{who}{s['calls']} model calls · {s['tokens']:,} tokens · {s['seconds']:.1f} s · saved to {s['path']}"


def _intro(l, system: str):
    """Header, the listing, the pipeline and the shared facts. Returns a view that prints the run as it happens."""
    from .evidence import gather, place_names
    from .showcase import LiveView, evidence_table, pipeline, STAGES
    from rich.padding import Padding
    from rich.text import Text
    header(f"{l.id} · {l.beds}-bed {l.type}, {l.address}, {l.suburb} · ${l.rent_weekly}/wk",
           f"Model: {llm.describe()} · both systems get the same model, facts and rules")
    pipeline("team" if system != "single" else "single")
    with console.status("[grey62]Gathering the facts (cached after the first time)…[/]", spinner="dots"):
        ev = gather(l, place_names(l))
    facts = rent_facts(l)
    view = LiveView(ev, facts)
    view.stage("tools")
    console.print(Padding(evidence_table(ev, facts), (0, 0, 0, 4)))
    view.shown_facts = True
    return view


@app.command()
def check(listing_id: str, single: bool = typer.Option(False, help="Use the single-agent baseline"),
          unlock_test: bool = typer.Option(False, help="Allow a test listing (only for the final run)")):
    """Run the agent team (or --single) live on one listing and save the run."""
    from .showcase import report_card
    l = _unlocked(listing_id, unlock_test)
    system = "single" if single else "team"
    view = _intro(l, system)
    out = _live_run(listing_id, system, unlock_test, view)
    console.print()
    title, colour = ("Single agent report", "blue") if single else ("Agent team report", GOLD)
    console.print(report_card(out["report"], title, colour, _footer(out["trace"])))


@app.command()
def compare(listing_id: str, unlock_test: bool = typer.Option(False, help="Allow a test listing (only for the final run)"),
            full: bool = typer.Option(False, "--full", help="Also print both full reports with the reasons")):
    """Team and single agent side by side on one listing."""
    from rich.columns import Columns
    from .showcase import comparison, report_card
    from .ui import report_panel
    l = _unlocked(listing_id, unlock_test)
    view = _intro(l, "team")
    team_out = _live_run(listing_id, "team", unlock_test, view)
    single_out = _live_run(listing_id, "single", unlock_test, view)
    t, s = team_out["report"], single_out["report"]
    comparison(t, s, _stats(team_out["trace"]), _stats(single_out["trace"]))
    console.print(f"Saved: {_stats(team_out['trace'])['path']} and {_stats(single_out['trace'])['path']} · "
                  f"replay with: vero replay {l.id}-team-1", style="grey50", highlight=False)
    if full:
        console.print(Columns([report_panel(t, footer=_footer(team_out["trace"]), render=False),
                               report_panel(s, footer=_footer(single_out["trace"]), render=False)]))


@app.command("try")
def try_listing(compare_too: bool = typer.Option(False, "--compare", help="Also run the single agent and show both side by side"),
                file: str = typer.Option(None, help="A listing JSON instead of typing it in")):
    """Check any Sydney rental ad now: type the address, rent and ad text, and the agent team checks it."""
    from .paths import TRY
    header("Check any listing", "Copy the details from any Sydney rental ad. Inner-Sydney suburbs get the most data.")
    TRY.mkdir(parents=True, exist_ok=True)
    n = 1
    while (TRY / f"T{n:02d}.json").exists():
        n += 1
    if file:
        listing = Listing.model_validate_json(open(file).read())
        listing.id = f"T{n:02d}"
    else:
        address = typer.prompt("Street address (e.g. 12/40 King St)")
        suburb = _clean_suburb(typer.prompt("Suburb"))
        postcode = typer.prompt("Postcode").strip()
        home_type = Prompt.ask("Type", choices=TYPES, default="unit", console=console)
        beds = typer.prompt("Bedrooms", type=int)
        rent = typer.prompt("Weekly rent ($)", type=int)
        parking = typer.prompt("Parking spaces", type=int, default=0)
        ad_text = _read_block("Ad text")
        listing = Listing(id=f"T{n:02d}", address=address, suburb=suburb, postcode=postcode, type=home_type, beds=beds,
                          parking=parking, rent_weekly=rent, seen=date.today().isoformat(), ad_text=ad_text)
    if listing.lat is None:
        with console.status("Finding it on the map (OpenStreetMap)..."):
            try:
                pos = geocode(f"{listing.address}, {listing.suburb} {listing.state} {listing.postcode}")
            except Exception:  # noqa: BLE001
                pos = None
        if pos:
            listing.lat, listing.lng = pos["lat"], pos["lng"]
            if not pos["exact"]:
                console.print("[yellow]Only the street matched, not the house number: walk times are close, not exact.[/]")
        else:
            typed = typer.prompt("Couldn't find it. Paste 'lat, lng' from Google Maps (right-click the home), or leave blank",
                                 default="", show_default=False)
            if m := re.match(r"\s*(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)", typed):
                listing.lat, listing.lng = float(m[1]), float(m[2])
    if not listing.comparables and microburbs_name(listing.suburb) and os.environ.get("MICROBURBS_KEY"):
        _pull_comps(listing)
    elif not listing.comparables:
        console.print(f"[grey62]No similar-ads feed for {listing.suburb}, so the rent will get no verdict (rule R2). Claims are still checked.[/]")
    save_listing(listing, "try")
    console.print(f"[grey62]Saved as {listing.id} (data/try, kept out of git). Run it again with: vero check {listing.id}[/]\n")
    if compare_too:
        compare(listing.id, unlock_test=False, full=False)
    else:
        check(listing.id, single=False, unlock_test=False)


@app.command("eval")
def evaluate(set: str = typer.Option("test", help="dev or test"), runs: int = typer.Option(3),
             only: str = typer.Option("", help="Comma-separated listing ids, for a quick try"),
             unlock_test: bool = typer.Option(False, "--unlock-test", help="Allow the locked test listings")):
    """Run both systems on a whole set, several times each. Picks up where it stopped."""
    import json as _json
    import time as _time
    from .agents import single, team
    from .data import list_listings
    from .labels import all_labels
    from .score import EVAL
    if set == "test":
        if not unlock_test:
            raise typer.Exit(console.print("[red]The test set is locked. Add --unlock-test for the final run.[/]") or 1)
        labelled = {k for k, v in all_labels().items() if v}
        missing = [l.id for l in list_listings("test") if l.id not in labelled]
        if missing:
            raise typer.Exit(console.print(f"[red]Label these first: {' '.join(missing)}[/]") or 1)
    listings = [l for l in list_listings(set) if not only or l.id in only.split(",")]
    folder = EVAL / set
    folder.mkdir(parents=True, exist_ok=True)
    jobs = [(l, s, r) for r in range(1, runs + 1) for l in listings for s in ("team", "single")]
    todo = [j for j in jobs if not (folder / f"{j[0].id}-{j[1]}-{j[2]}.report.json").exists()]
    header("Evaluation", f"{len(listings)} listings × {runs} runs × 2 systems · {llm.describe()}")
    console.print(f"{len(jobs) - len(todo)} done already, {len(todo)} to go")
    for i, (l, system, r) in enumerate(todo, 1):
        mod = team if system == "team" else single
        for wait in (0, 20, 60, 120):
            _time.sleep(wait)
            try:
                with console.status(f"[grey62]{i}/{len(todo)} · {l.id} · {system} · run {r}[/]"):
                    out = mod.run(l, r, folder=folder)
                break
            except Exception as e:  # noqa: BLE001 - rate limits and timeouts: wait and retry, then skip
                err = e
        else:
            console.print(f"[red]{l.id} {system} run {r} failed: {err}[/]")
            continue
        (folder / f"{l.id}-{system}-{r}.report.json").write_text(_json.dumps(out["report"], indent=1, ensure_ascii=False))
        rep = out["report"]
        console.print(f"{i}/{len(todo)}  {l.id} {system:<6} run {r}  rent {rep['rent']['verdict']:<10} {len(rep['claims'])} claims")
    console.print("Done. Run [bold]vero results --set " + set + "[/] for the table.")


@app.command()
def results(set: str = typer.Option("test", help="dev or test")):
    """Score every saved run against the labels, print the table and save results/summary.json."""
    import json as _json
    from rich.table import Table
    from .paths import RESULTS
    from .score import collect, summary
    rows = collect(set)
    if not rows:
        raise typer.Exit(console.print(f"[red]No runs yet. Run vero eval --set {set} first.[/]") or 1)
    s = summary(rows)
    header("Results", f"{set} set · scored against the hand-checked answers")
    pct = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    lines = [("Rent verdict right", "rent_accuracy", pct, True),
             ("Rent verdict too strong", "rent_overclaims", pct, False),
             ("Claims right (all checked claims)", "claim_accuracy_all", pct, True),
             ("Claims right (ones it judged)", "claim_accuracy", pct, True),
             ("Sure when the answer is 'can't tell'", "overclaim_rate", pct, False),
             ("True/false the wrong way round", "flipped_rate", pct, False),
             ("Same rent verdict every run", "rent_same_every_run", pct, True),
             ("Model calls per listing", "calls_per_listing", lambda v: f"{v:.1f}", None),
             ("Tokens per listing", "tokens_per_listing", lambda v: f"{v:,.0f}", None),
             ("Seconds per listing", "seconds_per_listing", lambda v: f"{v:.1f}", None),
             ("Reviewer changes per listing", "reviewer_changes_per_listing", lambda v: f"{v:.1f}", None)]
    tb = Table(show_edge=False, header_style=f"bold {GOLD}")
    tb.add_column("")
    for sys_ in ("team", "single"):
        tb.add_column("Agent team" if sys_ == "team" else "Single agent", justify="right")
    for name, key, fmt, higher in lines:
        vals = [s.get(x, {}).get(key) for x in ("team", "single")]
        cells = [fmt(v) if v is not None else "—" for v in vals]
        if higher is not None and None not in vals and vals[0] != vals[1]:
            win = 0 if (vals[0] > vals[1]) == higher else 1
            cells[win] = f"[bold green]{cells[win]}[/]"
        tb.add_row(name, *cells)
    console.print(tb)
    console.print(f"[grey62]{s.get('team', {}).get('runs', 0)} team runs, {s.get('single', {}).get('runs', 0)} single runs · "
                  "same model, effort, evidence and rules for both[/]")
    RESULTS.mkdir(exist_ok=True)
    from .score import breakdown
    s_out = s | {"team_breakdown": breakdown(set)}
    (RESULTS / f"summary-{set}.json").write_text(_json.dumps(s_out, indent=1))
    console.print(f"Saved results/summary-{set}.json")


if __name__ == "__main__":
    app()
