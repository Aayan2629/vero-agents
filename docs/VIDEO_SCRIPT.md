# Demo video script (under 3 minutes)

Record your screen with your voice, using QuickTime (File → New Screen Recording) or Loom. Make the terminal font big (Cmd + a few times) and the window wide.

**Before recording:** run both commands below once, so the facts are cached and nothing is slow on camera. Model answers can change a little between runs, so glance at the output and point at what's actually on screen; the lines below say what to look for.

---

## 1 · The problem (0:00–0:20)
**Screen:** a real rental ad on Domain, with "stroll to Central Station" highlighted.

> "Rental ads in Sydney say things like 'a stroll to Central Station' or 'moments from cafés'. Renters can't tell if that means 3 minutes or 15, or whether the rent is fair."

> "VERO uses a team of AI agents to fact-check rental ads, using real data."

## 2 · Listing 1: a false claim (0:20–1:00)
**Screen:** terminal. Run:

```bash
vero try --compare
```

Type: `50 Kippax Street` · `Surry Hills` · `2010` · `unit` · `2` · `1100` · `1`, then paste this ad text and type `END`:

```text
Sunny two-bedroom apartment in a quiet leafy street. Just moments from Central Station and a short stroll to the cafes of Crown Street. Walk to Prince Alfred Park. Secure parking included.
```

> "I can give it any Sydney listing." *(facts table appears)* "First, plain code with no AI gathers the facts: similar ads from Microburbs, real walking routes from OpenStreetMap, and City of Sydney data."

> *(rent agent)* "The rent is low: 1,100 a week against 1,250 for 13 similar homes."

> *(point at the FALSE chip)* "And here's the catch. 'Just moments from Central Station.' It's actually a 14-minute walk. False."

## 3 · Listing 2: true claims and a grey area (1:00–1:30)
**Screen:** run:

```bash
vero compare L05
```

> *(point at a TRUE claim)* "It's not just hunting for lies. 'Moments from Oxford Street and Hyde Park': 3 minutes. True."

> *(point at "endless bars", CAN'T TELL)* "And 'endless bars'? The data doesn't prove it, so VERO says can't tell instead of guessing."

> *(only if the side-by-side shows a disagreement)* "Here the single agent said true; the team held back, because there wasn't enough evidence."

## 4 · How the agents work together (1:30–2:00)
**Screen:** `docs/handoff-diagram.svg`.

> "Here's how it works. Tools gather the facts. A rent agent judges the price. A claims agent checks each selling point. Then a reviewer enforces the evidence rules: no evidence, no claim. If a check is weak, it sends it back to be redone."

> "To test whether a team is worth it, a single agent does the same job in one call, with the same model, facts and rules."

## 5 · Bugs we found and fixed (2:00–2:25)
**Screen:** the GitHub commit list, or `docs/EVIDENCE.md`, section "What we found".

> "Testing it on a new listing, we found a real bug: the reviewer's decision sometimes landed on the wrong claim. We fixed it and reran everything. That made the reviewer far more useful."

> "We also found the reviewer was too strict, cutting claims a walking route could check, and fixed that too."

## 6 · Testing and benchmarks (2:25–2:55)
**Screen:** run `vero results`, then show the table in `docs/EVIDENCE.md`.

> "We tested it on 30 real listings, locked before any agent saw them, three runs each, across three versions: 540 runs."

> "The team is more careful: it overclaims less, 10% against 12%, and flips true and false half as often. But it isn't more accurate, and it costs about twice as much. We report that honestly."

> "Limits: one person labelled the answers, and it covers inner Sydney."

> "VERO: every claim traced back to a source. The code and results are on GitHub."

---

**Fallback:** if a live run fails while recording, use `vero replay T01-team-1` or `vero replay L05-team-1`. They play back real saved runs with no model calls.
