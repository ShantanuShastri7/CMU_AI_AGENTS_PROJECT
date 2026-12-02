"""Run D adapter: overlay a predicted end date on saved fact stores of the report owner's frozen harness.

Usage: .venv/bin/python -I -B scripts/run_d_adapter.py zero-check
Rules (LIFETIME_MEMORY_TEAM_HANDOFF.md): facts without observed_at (undated sources) are never touched; a fact that already has a
source-stated valid_to keeps it; only operations in `ops` get an end date; every change is returned in a side table with provenance.
The harness package is imported from the repo root (one level above lifetime_memory/); nothing is written there.
"""
import datetime as dt, glob, json, os, sys

sys.dont_write_bytecode = True
FINAL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # repo root (holds memory_canvas, configs, data, runs)
sys.path.insert(0, FINAL)
from memory_canvas.types import Fact  # noqa: E402

PROVENANCE = "predicted, word prior"


def load_store(path):
    saved = json.load(open(path))
    return [Fact(**x) for x in saved["facts"]], saved


def overlay(facts, tau_days, ops=("set",)):
    """Return (new facts, changes). tau_days(fact) -> days or None. Input facts are not modified."""
    out, changes = [], {}
    never = overlay.never = []
    for f in facts:
        g = Fact(**{k: getattr(f, k) for k in f.__dataclass_fields__})
        if (f.observed_at is not None and f.valid_to is None and f.operation in ops and f.record_type == "fact"):
            tau = tau_days(f)
            if tau is not None:
                start = f.valid_from or f.observed_at
                try:
                    end = (dt.datetime.fromisoformat(start) + dt.timedelta(days=max(float(tau), 0.0))).isoformat()
                except OverflowError:  # a lifetime past year 9999 is "never ends", as in the Memora four-way run (infinite lifetime = no end date)
                    never.append(f.id)
                    continue
                g.valid_to = end
                changes[f.id] = {"predicted_valid_to": end, "provenance": PROVENANCE, "tau_days": float(tau)}
        out.append(g)
    return out, changes


def zero_check():
    stores = [p for p in glob.glob(os.path.join(FINAL, "runs/research-sail-v7/test-facts/stores/*.json")) if not p.endswith(".audit.json")]
    total = changed = dated = 0
    for p in stores:
        facts, _ = load_store(p)
        new, ch = overlay(facts, lambda f: 30.0, ops=("set", "add"))  # any lifetime at all: undated facts must stay untouched
        total += len(facts); dated += sum(f.observed_at is not None for f in facts)
        changed += len(ch) + sum(a != b for a, b in zip(facts, new))
    print(f"FactConsolidation stores {len(stores)}, facts {total}, facts with observed_at {dated}, facts changed by the adapter {changed}")
    return changed


if __name__ == "__main__":
    {"zero-check": zero_check}[sys.argv[1]]()
