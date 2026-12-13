# 🏠 VERO Agents

**Fact-checks Sydney rental ads with a team of AI agents.**

Rental ads say things like *"a stroll to Central Station"* or *"moments from cafés"*. Is that 3 minutes or 15? Is the rent fair? VERO checks, using real data.

Built for Track 1 (multi-agent systems) of the Next Genius × Elitico Hackathon, December 2026.

---

## 👀 What it does

```text
  YOU GIVE IT                          YOU GET BACK
  ───────────                          ────────────
  📍 the address                       💰 Rent: LOW
  💵 the weekly rent         ──▶          $1,100 vs $1,250 for 13 similar homes
  🛏️  bedrooms and type                ❌ FALSE       "moments from Central Station"   14 min walk
  📝 the ad text                       ✅ TRUE        "walk to Prince Alfred Park"      8 min walk
                                       ❔ CAN'T TELL  "quiet street"                    no data proves it
```

Every answer shows where it came from.

---

## 🤖 How it works

![How the agents pass work along](docs/handoff-diagram.svg)

| Step | Who | Job |
|---|---|---|
| 1️⃣ | **Tools** (plain code, no AI) | Gather facts: similar rental ads, real walking times, City of Sydney data |
| 2️⃣ | **Rent agent** | Is the rent fair, high or low next to truly similar homes? |
| 3️⃣ | **Claims agent** | Pulls each selling point out of the ad and checks it against the facts |
| 4️⃣ | **Reviewer** | Enforces the rule *"no evidence, no claim"*. Sends weak checks back once to be redone |

To test whether a team is worth it, a **single agent** does the same job in one call, with the same model, facts and rules.

---

## 📊 Results

We ran both on **30 real Sydney listings**, locked before any agent saw them, 3 times each.

| | 🤖🤖🤖 Agent team | 🤖 Single agent |
|---|---|---|
| Claims right | 52% | 54% |
| Says true/false when the honest answer is "can't tell" | **10%** | 12% |
| Gets true and false the wrong way round | **1%** | 2% |
| Rent verdict right | 100% | 100% |
| AI calls per listing | 3.4 | **1** |

**In one line:** the team is more careful, but not more accurate, and it costs about twice as much.

Along the way we found and fixed a bug (the reviewer's decision sometimes landed on the wrong claim) and reran everything. The full story, with honest limits, is in the **[evidence brief](docs/EVIDENCE.md)**.

---

## ▶️ Try it

**1. Install**

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
```

**2. Watch a saved run (no API key needed)**

```bash
vero replay sample
```

**3. Check any Sydney rental ad live** (needs API keys in a `.env` file)

```bash
vero try --compare
```

It asks for the address, rent, bedrooms and ad text, then runs the team and the single agent side by side.

---

## 🧰 Main commands

| Command | What it does |
|---|---|
| `vero try --compare` | Check any Sydney ad now |
| `vero compare L05` | Team vs single agent on a saved listing |
| `vero replay sample` | Play back a saved run, no key needed |
| `vero eval --set test --runs 3 --unlock-test` | Run the full test (180 runs) |
| `vero results` | Score the runs and print the results table |

More commands: run `vero --help`.

---

## 🗂️ Data sources

Microburbs (similar rental ads) · NSW Fair Trading (agreed rents) · OpenStreetMap (walking routes) · Overture (places) · City of Sydney open data (late-night trading, street trees, building work).

Works best in inner Sydney. Real ad text and API keys never go on GitHub.

---

<details>
<summary><b>More detail</b> (how the answers were labelled, scoring, folder layout, Mac fix)</summary>

**How the right answers were made.** One person labelled 3 listings by hand, which set the rules: "moments", "stroll" or "doorstep" means 5 minutes or less; "walk to" or "close to" means 15 or less; a stated number of minutes allows 2 more; vague phrases are can't tell; parking isn't a location claim. Claude pre-filled the other 27 with those rules from OpenStreetMap walking times (`vero/label_draft.py`), and the labeller reviewed and saved each one on a local page (`vero label-web`). Because the drafts use the same walking tool the agents get, agreement partly measures "follows the labeller's rules", not fully independent accuracy.

**Three versions of the results.** v1 had the reviewer bug. v2 fixed it (`_claim_for` in `vero/agents/team.py`). v3, the current code, also sends "other" claims that name a measured place back to the claims agent instead of cutting them; it was designed after seeing v1's test errors, so it isn't cleanly held out. Numbers for all three are in `results/` and the evidence brief.

**Scoring.** `vero/score.py` matches each system claim to a labelled claim by its words. A claim the system skipped counts as can't tell.

**Models.** Both systems use the same model and effort, from `.env`: `ANTHROPIC_API_KEY` gives `claude-opus-5-5`; otherwise the hackathon's Azure AI Foundry key gives `gpt-6.2-sol`.

**Layout.**

```text
vero/agents/   team.py (rent, claims, reviewer), single.py (baseline), prompts.py
vero/tools/    plain-code tools: similar ads, walk times, council data
vero/cli.py    the terminal app
runs/          saved runs (only the sample is on GitHub; real runs quote real ads)
results/       scored numbers (no ad text)
docs/          evidence brief, diagram, video script
```

**"No module named 'vero'" on a Mac with Python 3.14?** Put the venv outside the Desktop and link it:

```bash
python3 -m venv ~/.venvs/vero-agents && ~/.venvs/vero-agents/bin/pip install -e ".[dev]" && ln -s ~/.venvs/vero-agents .venv
```

See `DISCLOSURE.md` for what existed before the hackathon.

</details>
