"""The `vero` terminal app."""
from __future__ import annotations

import json
import os
import random
import re
import shutil
from datetime import date

import typer
from dotenv import load_dotenv
from rich.prompt import Prompt

from . import tools
from .data import list_listings, load_listing, next_id, save_listing
from .paths import DEV, INBOX, PRIVATE, ROOT, RUNS, TEST
from .schemas import Comparable, Listing
from .tools.geo import geocode
from .tools.microburbs import fetch_comparables, microburbs_name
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


@app.command()
def check(listing_id: str, single: bool = typer.Option(False, help="Use the single-agent baseline")):
    """Run the agent team (or --single) live on one listing. [Day 3]"""
    _soon("Day 3", "The live agent run")


@app.command()
def compare(listing_id: str):
    """Team and single agent side by side on one listing. [Day 4]"""
    _soon("Day 4", "The side-by-side comparison")


@app.command("eval")
def evaluate(set: str = typer.Option("dev", help="dev or test"), runs: int = typer.Option(3)):
    """Run both systems on a whole set, several times each. [Day 4]"""
    _soon("Day 4", "The evaluation")


@app.command()
def results():
    """Print the results table and write charts to results/. [Day 4]"""
    _soon("Day 4", "The results table")


if __name__ == "__main__":
    app()
