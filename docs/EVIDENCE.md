# VERO Agents: evidence brief

**Track 1, multi-agent systems.** VERO fact-checks Sydney rental ads: is the rent fair next to truly similar homes, and are the selling points ("stroll to Central Station") true? We tested whether splitting the job into three agents with a rule-enforcing reviewer beats one agent doing it all.

## Setup

| | |
|---|---|
| Test set | 30 real rental ads from 11 inner-Sydney suburbs (Surry Hills, Redfern, Zetland, Waterloo, Pyrmont, Potts Point and others), collected 12 Dec 2026, locked before any agent ran on them. 10 more were used for building. |
| Right answers | 30 rent verdicts and 204 claims (97 true, 21 false, 86 can't tell), written before any test run. See *Limitations* for how. |
| Systems | **Agent team**: rent agent → claims agent → reviewer (code rules + model), with one send-back round. **Single agent**: one call returns the whole report. |
| Held equal | Same model (gpt-6.2-sol, medium effort, Azure AI Foundry), same facts from the same tools, same rules text. |
| Runs | Each system on every listing 3 times: 180 runs per version. |
| Facts | Microburbs for-rent ads, NSW Fair Trading agreed rents, OpenStreetMap walking routes (OSRM), Overture places, City of Sydney open data (late-night trading, street trees, development applications). |

## Results

<!-- RESULTS:START -->
| Measure | Team v1 | Single v1 |
|---|---|---|
| Claims right (all 204 labelled) | 51% | **53%** |
| Said true/false where the answer is "can't tell" | **11%** | 12% |
| True/false the wrong way round | **0.9%** | 1.8% |
| Rent verdict right / same every run | 100% / 100% | 100% / 100% |
| Model calls · tokens · seconds per listing | 3.1 · 7,458 · 23.3 | **1 · 3,891 · 14.1** |
<!-- RESULTS:END -->

**What the reviewer did (v1, 90 team runs):** 252 changes, almost all under rule R1 ("no evidence, no claim"): 178 claims cut, 60 downgraded to can't tell, 9 sent back, 5 changed after a send-back. Of the changed claims that had a label, 7 moved closer to the label, 16 moved away and 117 made no difference.

## What we found

1. **The team is more careful, not more accurate.** It overclaims slightly less (11% vs 12%) and flips true/false half as often, but gets slightly fewer claims right overall, at about twice the cost and 1.7× the time.
2. **The reviewer is over-strict, in two places we can name.** (a) Its model pass downgraded walks to named places and café claims to "can't tell" even when the walk time supported them: 15 of the 16 "hurt" cases. (b) Code rule R1 cut 43 claims labelled true because the claims agent filed them under "other", a kind with no data source. Both are fixable, but only on the dev set, so they are not in these results.
3. **A real bug, found on a new listing.** The reviewer model sometimes returned the wrong claim's index, so a downgrade landed on another claim. Decisions now carry the claim's exact words and are matched on them. v1 was measured with the bug; v2 is the rerun with the fix. No prompts or rules were changed between v1 and v2.
4. **Rent verdicts are 100% for both**, because the rules decide them and both systems follow the rules. This row shows rule-following, not judgement.

## Limitations

- **One labeller.** The team is one person, so there is no two-labeller agreement figure.
- **Labels partly drafted by the tool the agents use.** The labeller answered 3 listings by hand, which set the rules (stroll ≈ 5 min, walk to ≈ 15 min, stated minutes + 2). The other 27 were pre-filled by Claude from OpenStreetMap walking times using those rules, then accepted by the labeller. Agreement with the labels therefore partly measures "follows the labeller's rules", not independent accuracy.
- **Coverage.** Similar ads come from Microburbs (about 29 inner-Sydney suburbs); council data is City of Sydney only.
- **Small set.** 30 listings and one model; differences of 1–2 points are within noise.

## Reproduce

```bash
vero eval --set test --runs 3 --unlock-test   # 180 runs, resumes if stopped
vero results --set test                        # this table, saved to results/summary-test.json
vero compare L05                               # one dev listing, both systems live
vero try --compare                             # any Sydney ad
```

Handoff diagram: [`docs/handoff-diagram.svg`](handoff-diagram.svg). Pre-existing work is listed in [`DISCLOSURE.md`](../DISCLOSURE.md).
