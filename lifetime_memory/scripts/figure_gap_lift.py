"""Draw the gap-and-lift figure from results/canvas_dev/dev_canvas.json (no model call).

Usage: .venv/bin/python -I -B scripts/figure_gap_lift.py [--out docs/reports/figures/gap_and_lift.png]
Bars are balanced accuracy on the 1,687 Memora masked dev pairs, with the persona-cluster 95% interval.
"""
import argparse, json, os, sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

ROWS = [
    ("recent", "Recent source text", "grey"), ("raw_rag", "Source-text retrieval", "grey"),
    ("C0", "C0 append-only facts", "grey"), ("C1", "C1 current snapshot", "grey"),
    ("C2", "C2 archive of versions", "grey"), ("C3", "C3 version chains", "grey"),
    ("life_word_prior", "C3 + word-prior end date", "blue"), ("life_kind_model", "C3 + per-kind end date", "blue"),
    ("life_oracle", "C3 + true end date (ceiling)", "green"),
]
COLOR = {"grey": "#8a93a6", "blue": "#2b5fd9", "green": "#1d7a4a"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "results", "canvas_dev", "dev_canvas.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "reports", "figures", "gap_and_lift.png"))
    a = ap.parse_args()
    rows = json.load(open(a.data))["rows"]
    fig, ax = plt.subplots(figsize=(8.2, 4.6), dpi=200)
    for i, (key, label, col) in enumerate(ROWS):
        r = rows[key]
        y = len(ROWS) - 1 - i
        ax.barh(y, r["ba"], color=COLOR[col], height=0.62)
        ax.errorbar(r["ba"], y, xerr=[[r["ba"] - r["ci"][0]], [r["ci"][1] - r["ba"]]], color="#1c2230", capsize=2, lw=1)
        ax.text(r["ba"] + 1.6, y, f"{r['ba']:.1f}", va="center", fontsize=9, color="#1c2230")
    ax.set_yticks(range(len(ROWS)))
    ax.set_yticklabels([r[1] for r in ROWS][::-1], fontsize=9)
    ax.axvline(50, color="#1c2230", lw=1, ls="--")
    ax.text(50.4, len(ROWS) - 0.45, "50 = chance", fontsize=8, color="#1c2230")
    ax.set_xlim(0, 105)
    ax.set_xlabel("Balanced accuracy on masked-update pairs (%)", fontsize=9)
    ax.set_title("Memory designs score 43 to 56; a predicted end date per fact lifts version chains to 69 or 89",
                 fontsize=9.5, loc="left")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.text(0.01, 0.01, "Memora masked dev, 1,687 pairs; provisional reader DeepSeek V4 Flash; bars show the persona-cluster 95% interval.",
             fontsize=7, color="#5d6678")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    fig.savefig(a.out)
    print(a.out)


if __name__ == "__main__":
    main()
