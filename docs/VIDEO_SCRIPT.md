# Demo video script (under 3 minutes)

Record the screen with QuickTime (File → New Screen Recording) or Loom, with your voice. Make the terminal font big (Cmd + a few times) and the window wide. Before recording, run the commands once so the facts are cached and nothing is slow.

## 0:00–0:20 · The problem
**Screen:** a real rental ad on Domain, with "stroll to Central Station" highlighted.

> "Rental ads in Sydney say things like 'a stroll to Central Station' or 'moments from cafés'. Renters can't easily tell if that means 3 minutes or 15, or if the rent is fair. VERO checks it, with real data."

## 0:20–1:40 · Live run
**Screen:** terminal. Run:

```bash
vero try --compare
```

Type the ad's address, suburb, postcode, type, bedrooms, rent and parking, paste the ad text, then `END`.

> "I give it any Sydney listing." *(while it gathers facts)* "Step one is plain code, no AI: similar ads from Microburbs, walking routes from OpenStreetMap, City of Sydney data."

> *(rent agent)* "The rent agent compares the rent with truly similar homes."

> *(claims agent)* "The claims agent copies each selling point and checks it against those facts."

> *(reviewer)* "And the reviewer enforces the evidence rules. If a claim has no evidence, it can't be called true."

> *(side by side)* "Here's the same job done by a single agent with the same model, facts and rules. Where they disagree, the team held back on a claim the single agent called true without evidence."

Point at one FALSE claim with its walk time ("moments from Central Station: 14 minutes").

## 1:40–2:30 · The honest results
**Screen:** run `vero results`, then show `docs/EVIDENCE.md`.

> "We ran both systems on 30 locked test listings, three times each, across three versions: 540 runs."

> "The team is more careful: it says true or false when the honest answer is 'can't tell' less often, and flips true and false half as often. But it isn't more accurate overall, and it costs about twice as much."

> "Along the way we found a bug where the reviewer's decision landed on the wrong claim. Fixing it made the reviewer far more useful. We also stopped it cutting claims a walking route could check, but that didn't change accuracy: the rest are things like 'heart of Surry Hills' that no tool can measure."

## 2:30–2:55 · Limits and close
> "Limits: one person labelled the answers, partly from the same walking tool, so it's a rule-following test, not a perfect accuracy one. Coverage is inner Sydney."

> "VERO: three agents, one reviewer, every claim traced back to a source. The code and results are on GitHub."

**Fallback:** if the live run fails while recording, use `vero replay T01-team-1` (or any saved run) instead. It plays back a real run with no model calls.
