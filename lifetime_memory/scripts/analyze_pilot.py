"""Analyse filled rater sheets.

Usage: .venv/bin/python scripts/analyze_pilot.py data/pilot/sheets/R1.csv data/pilot/sheets/R2.csv ... [--out results/pilot]
Each sheet is a CSV with columns item, gate (state|past), q1_situation_lasts, q2_reliable_until
(answers are bucket names: instant, seconds, minutes, hours, days, weeks, months, years, decades, centuries, forever).
The rater name is the file name. Writes <out>/pilot_analysis.json and .md. Reads no test data.
"""
import argparse, csv, json, os, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import rater_analysis as ra  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheets", nargs="+")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "pilot"))
    ap.add_argument("--n_boot", type=int, default=2000)
    a = ap.parse_args()
    rows = []
    for p in a.sheets:
        rater = os.path.splitext(os.path.basename(p))[0]
        for r in csv.DictReader(open(p)):
            rows.append({"rater": rater, "item": r["item"], "gate": r.get("gate", ""),
                         "q1": r["q1_situation_lasts"], "q2": r["q2_reliable_until"]})
    tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="")
    w = csv.DictWriter(tmp, ["rater", "item", "gate", "q1", "q2"])
    w.writeheader(); w.writerows(rows); tmp.close()
    q1, q2, gate, raters, items = ra.load_long(tmp.name)
    os.unlink(tmp.name)
    out = ra.analyse(q1, q2, gate, a.n_boot)
    os.makedirs(a.out, exist_ok=True)
    json.dump(out, open(os.path.join(a.out, "pilot_analysis.json"), "w"), indent=1)
    f = lambda v: f"{v[0]:.2f} [{v[1]:.2f}, {v[2]:.2f}]"
    L = [f"# Rater pilot: {out['n_raters']} raters, {out['n_items']} items\n",
         "Intervals: 95% percentile over resamples of items. Buckets: 0 instant ... 10 forever.\n",
         "| Measure | Q1 situation lasts | Q2 reliable until |", "|---|---|---|",
         f"| Krippendorff alpha, ordinal | {f(out['alpha_ordinal_q1'])} | {f(out['alpha_ordinal_q2'])} |",
         f"| Krippendorff alpha, interval | {f(out['alpha_interval_q1'])} | {f(out['alpha_interval_q2'])} |",
         f"| Mean gap between two raters (buckets) | {f(out['gap_q1'])} | {f(out['gap_q2'])} |",
         f"| Pairs within one bucket | {f(out['within1_q1'])} | {f(out['within1_q2'])} |\n",
         "| Comparison of the two questions | Value |", "|---|---|",
         f"| Mean of (Q2 − Q1) per item, buckets | {f(out['mean_diff_q2_minus_q1'])} |",
         f"| Wilcoxon p on item differences (exploratory) | {out['wilcoxon_p_item_diff']:.3f} |",
         f"| Spearman of item means | {f(out['spearman_item_means'])} |",
         f"| Items whose medians are within one bucket | {f(out['share_items_median_within1'])} |",
         f"| Gap of one rater between Q1 and Q2 ÷ gap between two raters on one question | {f(out['cross_to_between_ratio'])} |"]
    if "alpha_nominal_gate" in out:
        L.append(f"| Gate (state / past) agreement, nominal alpha | {f(out['alpha_nominal_gate'])} |")
    for k in ("past", "state"):
        if f"mean_diff_{k}_items" in out:
            v = out[f"mean_diff_{k}_items"]
            L.append(f"| Mean of (Q2 − Q1) on items most raters call {k} (n={v['n_items']}) | {v['value']:.2f} |")
    open(os.path.join(a.out, "pilot_analysis.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
