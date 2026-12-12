# VERO Agents

Three AI agents that fact-check Sydney rental ads, tested against one agent working alone.
Built for Track 1 (multi-agent systems) of the Next Genius × Elitico End-of-Year Hackathon, December 2026.

- **Rent agent** picks the truly similar ads and says whether the rent is fair, high or low.
- **Claims agent** turns selling points ("2 min to the station") into checks and runs them.
- **Reviewer agent** enforces the evidence rules and can send work back once.

**Evidence brief:** [`docs/EVIDENCE.md`](docs/EVIDENCE.md) · **Handoff diagram:**

![Handoff diagram](docs/handoff-diagram.svg)

## Try it

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
```

```bash
vero replay sample
```

`vero replay` plays a saved run and needs no API key. The `sample` run is made up and labelled as such: it only shows the layout.

If `vero` says "No module named 'vero'" on a Mac with Python 3.14, your Desktop may be marking the venv's files as hidden, and Python 3.14 skips hidden `.pth` files. Put the venv outside the Desktop and link it:

```bash
python3 -m venv ~/.venvs/vero-agents && ~/.venvs/vero-agents/bin/pip install -e ".[dev]" && ln -s ~/.venvs/vero-agents .venv
```

## Commands

| Command | What it does | Status |
| --- | --- | --- |
| `vero listings` | Counts listings in each folder (test stays closed) | Ready |
| `vero add` | Adds a listing step by step and pulls its similar ads from Microburbs | Ready |
| `vero comps L01` | Pulls a listing's similar ads from Microburbs again (`--refresh` skips today's cache) | Ready |
| `vero label L01 --by aayan` | Writes the right answer for a listing: rent verdict and each claim, checked by a person | Ready |
| `vero label-web` | The same, on a local page: phrases picked out, walking-route links, one click per answer | Ready |
| `vero labels` | How many test listings are labelled | Ready |
| `vero split` | Moves the inbox into 10 dev and 30 test listings, once | Ready |
| `vero tools L01` | Runs every plain-code tool on a listing | Ready |
| `vero replay L01` | Plays a saved run | Ready |
| `vero check L01` | Runs the agent team live (`--single` for the baseline) | Ready |
| `vero compare L01` | Team and single agent side by side | Ready |
| `vero try` | Check any Sydney rental ad now: type the address, rent and ad text (`--compare` adds the single agent) | Ready |
| `vero eval --set test --runs 3 --unlock-test` | Runs both systems on every test listing, 3 times each; resumes if stopped | Ready |
| `vero results` | Scores every run against the labels and prints the table | Ready |

## Layout

```text
vero/agents/    team.py (rent, claims, reviewer), single.py (baseline), prompts.py, shapes.py
vero/tools/     plain-code tools: agreed rents, similar ads, walk times, council data
vero/trace.py   the handoff log: one JSON line per step, in runs/
vero/cli.py     the terminal app
data/           bundled datasets; inbox/, dev/, test/ listings; labels/
runs/           saved runs, so everything replays without a key
```

## Rules for the team

1. Nobody tunes prompts on `data/test/`. Use `data/dev/`.
2. Labels for the test listings are written before any agent runs on them.
3. Real ad text never goes on GitHub. `data/inbox`, `data/dev`, `data/test` and `data/private` are git-ignored until listings are rewritten in our own words.
4. API keys live in `.env` only.

## Similar ads (Microburbs)

`vero add` pulls every rental ad in the same suburb with the same bedrooms from Microburbs (`MICROBURBS_KEY` in `.env`), the feed the extension uses, and saves them into the listing file. Each eval run sees the same ads, and replays need no key.

- **Only the City of Sydney's 29 suburbs.** The hackathon key covers Surry Hills, Redfern, Glebe, Pyrmont, Zetland, Waterloo, Darlinghurst, Potts Point and the rest (list in `vero/tools/microburbs.py`). Collect the 40 listings there. Outside that area, `vero add` asks you to type similar ads in.
- **The feed stops at its snapshot date (30 Oct 2026 for now).** Ad age for rule R6 counts back from that date, not from today, otherwise every ad would look too old. Ads with no date never count.
- **Advertised rents, not signed leases.** Agreed (bond) rents stay a guide only (R5).

## Labelling (Day 2)

All 30 test listings were labelled **before any agent ran on them**. One person labelled them (the team is one person), so there is no two-labeller agreement figure; 5 listings will be re-labelled blind a day later as a consistency check. `vero label` shows the ad, the rent facts and the strongest verdict the rules allow, then asks for:

- **Rent verdict:** `fair`, `a_bit_high`, `high`, `low` or `no_verdict`. The rules (VERO's own): under 5 like-for-like ads, no verdict; up to 3% above the middle is fair; `high` needs 8+ ads and more than 8% above; `low` needs 8+ ads and more than 8% below. Override the suggestion when the ad shows the comparison is wrong (a "1-bed" that is really a studio, rooms in a share house).
- **Claims:** copy each checkable claim word for word, mark it `true`, `false` or `cant_tell`, and say how you checked (Google Maps walking route, Street View, council map).

Labels are saved to `data/labels/<id>.<name>.json`.

**Faster: `vero label-web`.** Opens a local page (http://127.0.0.1:8765) with each test ad's checkable phrases already picked out, a Google Maps walking-route link for each named place, and True / False / Can't tell / Not a claim buttons. The rent verdict starts at what the rules allow. A model picks *which* phrases to show (saved in `data/labels/_phrases.json`); whether each is true is the labeller's own answer from Google Maps, and every label saved from the page says so in its notes. Labels stay out of git because they quote real ads.

**How the 30 labels were made (say this in the evidence brief).** The labeller answered L01, L03 and L04 by hand. Those answers set the rules: "moments", "stroll" or "doorstep" means 5 minutes or less; "walk to", "close to" or a bare place name means 15 or less; a stated number of minutes allows 2 more; vague phrases with no named place are can't tell; parking is not a location claim. For the other 27, Claude pre-filled answers with those rules from OpenStreetMap walking times (`vero/label_draft.py`), and the labeller reviewed and saved each listing on the page. Every such label says so in its notes. Because the drafts use the same walk-time tool the agents get as evidence, agreement with the labels partly measures "follows the labeller's rules", not fully independent accuracy.

## The agents (Day 3)

`vero check L05` runs the team on one listing and prints each step as it happens. `vero check L05 --single` runs the baseline. `vero compare L05` runs both and shows where they differ. Every run is saved to `runs/` and `vero replay` plays it back with no key.

| Step | Who | What |
|---|---|---|
| 1 | Tools (code) | Walk times, late-night areas, street trees, building work, similar ads. Run before the clock starts, so timings measure the agents only |
| 2 | Rent agent | Verdict and one sentence why. Also says if the ad isn't a normal lease (rooms in a share house, furnished, a studio sold as a 1-bed) |
| 3 | Claims agent | Copies each checkable selling point word for word and judges it against the evidence |
| 4 | Reviewer (code) | R2 to R4 and R6: the rent verdict ends as exactly what the rules allow. R1: a claim with no data source is cut, and one citing no evidence with data becomes can't tell |
| 5 | Reviewer (model) | Checks each remaining true/false claim against its evidence: approve, downgrade, or send back to the claims agent once with what to fix |

The baseline is one call with the same model, effort, evidence and rules text, and no reviewer. Each change the reviewer makes is logged with its rule, which is the "review changed the result" evidence for Track 1.

**Model and key.** Both systems always use the same model and effort (`VERO_MODEL`, `VERO_EFFORT`, default `medium`), picked from `.env`:
- `ANTHROPIC_API_KEY` set: `claude-opus-5-5` on Anthropic's API, with server-side refusal fallbacks.
- Otherwise `AZURE_FOUNDRY_ENDPOINT` and `AZURE_FOUNDRY_KEY` (the hackathon's Azure AI Foundry resource): `gpt-6.2-sol`, the newest of its four OpenAI deployments. A `VERO_MODEL` starting with `claude` uses a Claude deployment there instead, if one is added.
- Neither: an `ant auth login` sign-in.

The terminal header shows which model ran. Real runs stay out of git (`runs/L*`) because they quote real ads.

**Named places.** When an ad names a place ("stroll to Central Station", "moments from Hyde Park"), one shared model call lists the names (cached per ad, counted for neither system), then code finds each one: stations from the OpenStreetMap list, shops and venues from Overture, and anything else from OpenStreetMap Nominatim within about 3 km, measured to the nearest edge of a park or street, not its centre. The name must match, so "Chin Chin" never becomes a different restaurant. Both systems get these walks as the `walk_to_named` evidence entry. Without a number, the agents read "moments" or "stroll" as about 5 minutes and "walk to" as about 15.

**Station walks** use OpenStreetMap's current station list (`data/stations-sydney.json`, from `scripts/fetch_stations.py`), because the Overture places file had closed and mislabelled stations (it put a "Chatswood" station in the CBD).

## Check any listing

`vero try` asks for the street address, suburb, postcode, type, bedrooms, weekly rent and the ad text (paste it, then type END). It finds the home on the map, pulls similar ads from Microburbs where the suburb is covered, and runs the agent team live. `vero try --compare` runs the single agent too and shows both side by side. These one-off checks are saved as `T01`, `T02`… in `data/try/` (kept out of git) and are never part of the test.

What it covers best: inner-Sydney suburbs. Walking routes work anywhere; similar ads need one of the ~29 Microburbs suburbs (otherwise the rent gets no verdict, rule R2); late-night trading, street trees and building work are City of Sydney data.

## Scoring and results (Day 4)

`vero eval --set test --runs 3 --unlock-test` runs the team and the single agent on all 30 test listings, three times each (180 runs), and saves each report to `runs/eval/test/` (kept out of git). It refuses to start until every test listing has a label, picks up where it stopped, and waits and retries on rate limits.

`vero results` scores every saved run against the labels (`vero/score.py`) and saves the numbers to `results/summary-test.json`:

| Measure | Meaning |
|---|---|
| Rent verdict right | Same verdict as the label |
| Rent verdict too strong | Said high, low or a bit high when the label is fair or no verdict |
| Claims right (all checked claims) | Over every labelled claim; a claim the system didn't mention counts as can't tell |
| Claims right (ones it judged) | Only the labelled claims the system mentioned |
| Sure when the answer is "can't tell" | Said true or false where the labeller couldn't settle it: the overclaiming the reviewer exists to stop |
| True/false the wrong way round | Said true when the label is false, or the reverse |
| Same rent verdict every run | Consistency across the three runs |
| Calls, tokens, seconds per listing | The cost of the extra agents |

**Two versions of the results.** v1 (`results/summary-test-v1.json`) was measured with a bug: the reviewer model sometimes gave the wrong claim's index, so a downgrade could land on a different claim. The fix (`_claim_for` in `vero/agents/team.py`) makes the reviewer copy the claim's quote and matches on that. It is a bug fix found while checking a new listing, not tuning on the test set; both versions are reported. v3 (`results/summary-test-v3.json`, the current code) adds one change: a claim filed under "other" that names a place the tools measured is sent back to the claims agent with the walk time instead of being cut. It was designed after reading v1's test errors, so it is not cleanly held out; see `docs/EVIDENCE.md`.

A system's claim is matched to a labelled claim by the same words (exact, one inside the other, or at least half the words shared).

See `DISCLOSURE.md` for what existed before the hackathon.
