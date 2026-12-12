from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
INBOX = DATA / "inbox"      # new listings, before the dev/test split
DEV = DATA / "dev"          # 10 listings for building and tuning prompts
TEST = DATA / "test"        # 30 locked listings for the final comparison
LABELS = DATA / "labels"    # hand-written right answers, one file per test listing
TRY = DATA / "try"        # one-off checks from `vero try`, never part of the test
PRIVATE = DATA / "private"  # original ad text, never committed
RUNS = ROOT / "runs"
RESULTS = ROOT / "results"
CACHE = ROOT / ".cache"

SPLITS = {"inbox": INBOX, "dev": DEV, "test": TEST, "try": TRY}
