# VERO Agents: evidence brief

**Track 1, multi-agent systems.** VERO fact-checks Sydney rental ads: is the rent fair next to truly similar homes, and are the selling points ("stroll to Central Station") true? We tested whether splitting the job into three agents with a rule-enforcing reviewer beats one agent doing it all.

## Setup

| | |
|---|---|
| Test set | 30 real rental ads from 11 inner-Sydney suburbs (Surry Hills, Redfern, Zetland, Waterloo, Pyrmont, Potts Point and others), collected 12 Dec 2026, locked before any agent ran on them. 10 more were used for building. |
| Right answers | 30 rent verdicts and 204 claims (97 true, 21 false, 86 can't tell), written before any test run. See *Limitations* for how. |
| Systems | **Agent team**: rent agent → claims agent → reviewer (code rules + model), with one send-back round. **Single agent**: one call returns the whole report. |
| Held equal | Same model (gpt-6.2-sol, medium effort, Azure AI Foundry), same facts from the same tools, same rules text. |
| Runs | Each system on every listing 3 times: 180 runs per version, 540 in all. |
| Facts | Microburbs for-rent ads, NSW Fair Trading agreed rents, OpenStreetMap walking routes (OSRM), Overture places, City of Sydney open data (late-night trading, street trees, development applications). |

## Results

<!-- RESULTS:START -->
| Measure | Team v1 | Single v1 | Team v2 | Single v2 | **Team v3** | **Single v3** |
|---|---|---|---|---|---|---|
| Claims right (all 204 labelled) | 51% | 53% | 53% | 54% | **52%** | **54%** |
| Said true/false where the answer is "can't tell" | 11% | 12% | 9% | 11% | **10%** | **12%** |
| True/false the wrong way round | 0.9% | 1.8% | 1% | 2% | **1%** | **2%** |
| Rent verdict right / same every run | 100 / 100% | 100 / 100% | 100 / 100% | 100 / 100% | **100 / 100%** | **100 / 100%** |
| Model calls per listing | 3.1 | 1 | 3.1 | 1 | **3.4** | **1** |
| Tokens per listing | 7,458 | 3,891 | 7,399 | 3,940 | **8,117** | **3,903** |

v1: first run. v2: reviewer decision bug fixed. v3: the current code (adds the named-place recheck). Seconds per listing are left out: v2 and v3 ran alongside other runs on a shared rate limit, so times aren't comparable.
<!-- RESULTS:END -->

**What the reviewer did (90 team runs each):** v1 made 252 changes (178 cuts, 60 downgrades), v2 232, v3 229 (155 cuts, 54 downgrades, 19 send-backs), almost all under rule R1 ("no evidence, no claim"). Changed claims that moved closer to / further from the label: v1 7 / 16, v2 17 / 23, v3 22 / 23.

## What we found

1. **The team is more careful, not more accurate.** In every version it says true or false less often when the honest answer is "can't tell" (10% vs 12% in v3) and flips true/false about half as often. But it gets 1–2 points fewer claims right overall, at about twice the tokens and 3.4 model calls instead of 1.
2. **A real bug, found on a new listing.** The reviewer model sometimes returned the wrong claim's index, so a downgrade landed on another claim. Decisions now carry the claim's exact words and are matched on them (v2). This improved the reviewer from 7 helpful / 16 harmful changes to 17 / 23, and narrowed the gap to the single agent.
3. **Fixing the over-strict reviewer didn't move accuracy.** v1 showed R1 cutting claims filed under "other" that name a place the tools had measured. v3 sends those back to the claims agent with the walk time instead: such cuts went from 21 (v2) to 0. Accuracy stayed level (52% vs 53%, within noise), because most remaining true-labelled cuts are phrases like "heart of Surry Hills" that no tool measures. A second change, telling the reviewer to approve walks that meet the guide, was tried on the dev set, made things no better there, and was dropped.
4. **Rent verdicts are 100% for both**, because the rules decide them and both systems follow the rules. This row shows rule-following, not judgement.

## Limitations

- **One labeller.** The team is one person, so there is no two-labeller agreement figure.
- **Labels partly drafted by the tool the agents use.** The labeller answered 3 listings by hand, which set the rules (stroll ≈ 5 min, walk to ≈ 15 min, stated minutes + 2). The other 27 were pre-filled by Claude from OpenStreetMap walking times using those rules, then accepted by the labeller. Agreement with the labels therefore partly measures "follows the labeller's rules", not independent accuracy.
- **Coverage.** Similar ads come from Microburbs (about 29 inner-Sydney suburbs); council data is City of Sydney only.
- **v3 is not cleanly held out.** The named-place recheck was designed after reading v1's test errors (dev listings showed no such cuts). v2 is a bug fix, not tuning. Treat v1 and v2 as the cleaner comparison.
- **Small set.** 30 listings and one model; differences of 1–2 points are within noise.

## Reproduce

```bash
vero eval --set test --runs 3 --unlock-test   # 180 runs, resumes if stopped
vero results --set test                        # this table, saved to results/summary-test.json
vero compare L05                               # one dev listing, both systems live
vero try --compare                             # any Sydney ad
```

Handoff diagram: [`docs/handoff-diagram.svg`](handoff-diagram.svg). Pre-existing work is listed in [`DISCLOSURE.md`](../DISCLOSURE.md).
