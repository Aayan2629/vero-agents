# VERO Agents

Three AI agents that fact-check Sydney rental ads, tested against one agent working alone.
Built for Track 1 (multi-agent systems) of the Next Genius × Elitico End-of-Year Hackathon, December 2026.

- **Rent agent** picks the truly similar ads and says whether the rent is fair, high or low.
- **Claims agent** turns selling points ("2 min to the station") into checks and runs them.
- **Reviewer agent** enforces the evidence rules and can send work back once.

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
| `vero split` | Moves the inbox into 10 dev and 30 test listings, once | Ready |
| `vero tools L01` | Runs every plain-code tool on a listing | Ready |
| `vero replay L01` | Plays a saved run | Ready |
| `vero check L01` | Runs the agent team live (`--single` for the baseline) | Day 3 |
| `vero compare L01` | Team and single agent side by side | Day 4 |
| `vero eval --set test --runs 3` | Runs both systems on a whole set | Day 4 |
| `vero results` | Results table and charts | Day 4 |

## Layout

```text
vero/agents/    the three agents and the single-agent baseline (Day 3)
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

## Open questions

## Similar ads (Microburbs)

`vero add` pulls every rental ad in the same suburb with the same bedrooms from Microburbs (`MICROBURBS_KEY` in `.env`), the feed the extension uses, and saves them into the listing file. Each eval run sees the same ads, and replays need no key.

- **Only the City of Sydney's 29 suburbs.** The hackathon key covers Surry Hills, Redfern, Glebe, Pyrmont, Zetland, Waterloo, Darlinghurst, Potts Point and the rest (list in `vero/tools/microburbs.py`). Collect the 40 listings there. Outside that area, `vero add` asks you to type similar ads in.
- **The feed stops at its snapshot date (30 Oct 2026 for now).** Ad age for rule R6 counts back from that date, not from today, otherwise every ad would look too old. Ads with no date never count.
- **Advertised rents, not signed leases.** Agreed (bond) rents stay a guide only (R5).

## Open questions

- **The model.** Default `claude-sonnet-5-5` for both systems; the same model must run the team and the baseline.

See `DISCLOSURE.md` for what existed before the hackathon.
