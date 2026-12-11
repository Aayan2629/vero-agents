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

## Commands

| Command | What it does | Status |
| --- | --- | --- |
| `vero listings` | Counts listings in each folder (test stays closed) | Ready |
| `vero add` | Adds a listing step by step, with its similar ads | Ready |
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

- **Where similar ads come from.** Day 1 uses the similar ads saved with each listing (`vero add` asks for them). The extension pulls them from Microburbs, which needs a key.
- **The model.** Default `claude-sonnet-5-5` for both systems; the same model must run the team and the baseline.

See `DISCLOSURE.md` for what existed before the hackathon.
