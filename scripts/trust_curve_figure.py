"""Draw the phase 3 poster figure (PNG and PDF) from the report's curve CSV.

    python3 scripts/trust_curve_figure.py --curve results/trust_curve/test_curve.csv \\
        --output results/trust_curve/trust_curve

One panel per duration class and one line per version, with the story-bootstrap bands from the
CSV. The strip above each panel shows the right answer at each delay. Every number drawn comes
from the CSV. Needs matplotlib, which the rest of the project does not.

Colours are the first three slots of a palette checked for colour-blind readers. Two are light
on white, so each version also has its own marker, the legend shows both, the last points are
labelled (with one range where the lines end together), and the same numbers are in the CSV.
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

import sys

import matplotlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memory_canvas.freshness_suite import NO_FOLLOWUP, trust_label  # noqa: E402

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FixedLocator, NullLocator, PercentFormatter  # noqa: E402

VERSIONS = (('baseline', 'Baseline', '#257de0', 'o'),
            ('status', 'Time label, called reliable', '#f47230', 's'),
            ('status_hint', 'Time label, called reliable, plus the hint', '#00b894', '^'))
# One kind stands for its class in trust_label, which scores every kind of a class the same way.
PANELS = (('short', 'Short stays', 'conference, family weekend, wedding, workshop', 'conference'),
          ('medium', 'Medium stays', 'house-sitting, internship, semester, work project', 'semester'),
          ('long', 'Long stays', 'new job, bought a house, grad school, lives there', 'lives'))
INK, SECONDARY, GRID, AXIS, SURFACE = '#191919', '#666666', '#e7e7e7', '#c2c2c2', '#ffffff'
LABEL_GAP = .075  # minimum gap between last points before they are labelled


def load(path: Path) -> dict:
    points = defaultdict(list)
    with path.open(newline='') as handle:
        for row in csv.DictReader(handle):
            if row['group_type'] == 'class':
                points[row['group'], row['version']].append(
                    (int(row['day']), float(row['share']), float(row['low']), float(row['high']), int(row['n'])))
    return {key: sorted(values) for key, values in points.items()}


def right_answers(kind: str, days: list[int]) -> list[tuple[int, int, str | None]]:
    """(first day, last day, right answer) for each run of probed days with the same answer."""
    runs = []
    for day in days:
        label = trust_label(kind, NO_FOLLOWUP, day)
        answer = label[0] if label else None
        if runs and runs[-1][2] == answer:
            runs[-1] = (runs[-1][0], day, answer)
        else:
            runs.append((day, day, answer))
    return runs


def draw_right_answers(ax, kind: str, days: list[int]) -> None:
    across = ax.get_xaxis_transform()
    for first, last, answer in right_answers(kind, days):
        low, high = (first * .88, last * 1.14)
        ax.plot([low, high], [1.045, 1.045], transform=across, color=INK if answer else AXIS,
                linewidth=2.2 if answer else 1, solid_capstyle='butt', clip_on=False)
        ax.text((low * high) ** .5, 1.06, answer or 'not scored', transform=across, ha='center', va='bottom',
                fontsize=8.5, color=INK if answer else SECONDARY, fontweight='bold' if answer else 'normal')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--curve', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='Path without a suffix; writes .png and .pdf')
    args = parser.parse_args()
    points = load(args.curve)
    days = sorted({day for values in points.values() for day, *_ in values})
    plt.rcParams.update({'font.family': 'sans-serif', 'font.size': 9.5, 'pdf.fonttype': 42,
                         'font.sans-serif': ['Arial', 'Helvetica', 'DejaVu Sans'],
                         'text.color': INK, 'axes.edgecolor': AXIS, 'axes.labelcolor': SECONDARY,
                         'xtick.color': SECONDARY, 'ytick.color': SECONDARY})
    figure, axes = plt.subplots(1, 3, figsize=(12.6, 5.3), sharey=True, facecolor=SURFACE)
    figure.subplots_adjust(left=.08, right=.96, bottom=.165, top=.645, wspace=.12)
    for ax, (stay_class, title, kinds, kind) in zip(axes, PANELS, strict=True):
        ends = []
        for version, name, colour, marker in VERSIONS:
            values = points[stay_class, version]
            x, share, low, high = (list(column) for column in list(zip(*values))[:4])
            ax.fill_between(x, low, high, color=colour, alpha=.12, linewidth=0, zorder=2)
            ax.plot(x, share, color=colour, linewidth=2, marker=marker, markersize=7.5, markeredgecolor=SURFACE,
                    markeredgewidth=1.4, solid_joinstyle='round', solid_capstyle='round', label=name, zorder=3)
            ends.append(share[-1])
        gaps = [b - a for a, b in zip(sorted(ends), sorted(ends)[1:])]
        if min(gaps) >= LABEL_GAP:
            for value in ends:
                ax.annotate(f'{value:.0%}', (days[-1], value), xytext=(9, 0), textcoords='offset points',
                            va='center', fontsize=9, color=INK)
        elif max(ends) - min(ends) < LABEL_GAP:
            # The lines end together, so one label gives their range.
            low, high = f'{min(ends):.0%}', f'{max(ends):.0%}'
            ax.annotate(low if low == high else f"{low.rstrip('%')}–{high}", (days[-1], sum(ends) / len(ends)),
                        xytext=(9, 0), textcoords='offset points', va='center', fontsize=9, color=INK)
        stories = points[stay_class, 'baseline'][0][4]
        ax.text(0, 1.32, title, transform=ax.transAxes, fontsize=12.5, fontweight='bold', va='bottom')
        ax.text(0, 1.305, f'{kinds}\n{stories} stories', transform=ax.transAxes, fontsize=8.6, color=SECONDARY,
                va='top', linespacing=1.35)
        ax.set_xscale('log')
        ax.set_xlim(.85, 135)
        ax.set_ylim(-.02, 1.02)
        ax.xaxis.set_major_locator(FixedLocator(days))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_xticklabels([str(d) for d in days])
        ax.yaxis.set_major_locator(FixedLocator([0, .25, .5, .75, 1]))
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.grid(axis='y', color=GRID, linewidth=1)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=9)
        for side in ('top', 'right', 'left'):
            ax.spines[side].set_visible(False)
        draw_right_answers(ax, kind, days)
    axes[0].set_ylabel("Searched the stay's city", fontsize=9.5)
    axes[0].annotate('Right answer:', (0, 1.06), xycoords='axes fraction', xytext=(-9, 0), textcoords='offset points',
                     ha='right', va='bottom', fontsize=8.5, color=SECONDARY)
    figure.supxlabel('Days since the user mentioned the stay (log scale)', x=.52, y=.073, fontsize=9.5, color=SECONDARY)
    figure.text(.08, .965, "How often the agent still searches the city, by time since the user mentioned it",
                fontsize=15, fontweight='bold', va='top')
    handles, labels = axes[0].get_legend_handles_labels()
    legend = figure.legend(handles, labels, loc='upper left', bbox_to_anchor=(.072, .915), ncol=3, frameon=False,
                           fontsize=10, handlelength=2.4, columnspacing=2.2)
    for text in legend.get_texts():
        text.set_color(INK)
    figure.text(.08, .018, 'Bands: 95% bootstrap intervals over stories. Full-archive C2 with room for 32 '
                'records. GLM 5.3 Flash, one run per version. Descriptive: no tests are attached to these curves.',
                fontsize=8, color=SECONDARY, va='bottom')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ('.png', '.pdf'):
        # Fixed metadata, so drawing the same CSV again gives the same files.
        metadata = {'Software': None} if suffix == '.png' else {'CreationDate': None, 'ModDate': None}
        figure.savefig(args.output.with_suffix(suffix), dpi=300, facecolor=SURFACE, metadata=metadata)
        print(f'Wrote {args.output.with_suffix(suffix)}')


if __name__ == '__main__':
    main()
