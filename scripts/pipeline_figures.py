"""Draw the two phase 4 poster figures (PNG and PDF) and save the numbers each one draws (CSV).

    python3 scripts/pipeline_figures.py --configs results/pipeline_fix/test_configs.csv \\
        --causes results/pipeline_fix/test_error_causes.csv --output-dir results/pipeline_fix

accuracy_by_config: full-timeline success and during-trip accuracy for each config, with 95%
bootstrap intervals over timelines. The full fix is blue, the current system dark gray, the rest light.
error_causes: why errors happened before (R0+E0) and after (R1+E1) the fixes, by the first step
where the needed memory was lost (the `single` reading of memory_canvas.error_attribution).
Both figures use the report's CSV files. Needs matplotlib, which the rest of the project does not.

The stacked bars use the palette's first slots in their fixed order, checked for colour-blind
readers. Some are light on white, so segments are labelled where the label fits, the legend
names each colour, and the CSV has every number.
"""
import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FixedLocator, MaxNLocator, PercentFormatter  # noqa: E402

CURRENT, FIXED, OTHER = '#5f6368', '#257de0', '#b9c2cc'
INK, SECONDARY, GRID, AXIS, SURFACE = '#191919', '#666666', '#e7e7e7', '#c2c2c2', '#ffffff'
GROUPS = (
    ('Full archive (C2)', (
        ('r0_e0', 'R0+E0', 'current system'),
        ('r1_e0', 'R1+E0', 'pin dated records, newest first'),
        ('r2_e0', 'R2+E0', 'planner writes the search terms'),
        ('k32_e0', 'K32+E0', 'show up to 32 keys, not 8'),
        ('r0_e1', 'R0+E1', 'one dated fact per trip'),
        ('r1_e1', 'R1+E1', 'both fixes'),
        ('r2_e1', 'R2+E1', 'planner and one dated fact'))),
    ('2,400-byte store (C2_pending_active)', (
        ('store2400_r0_e0', 'R0+E0', 'current system'),
        ('store2400_r0_e1', 'R0+E1', 'one dated fact per trip'))))
PANELS = (('full_timeline', 'Full timeline', 'all three action probes right'),
          ('during', 'During the trip', 'that one probe right'))
# step -> (legend label, colour, label colour inside the segment). Steps not listed are folded into OTHER_STEPS.
SEGMENTS = (
    (('extraction',), 'Extraction: no single record had what was needed', '#257de0', '#ffffff'),
    (('ranking',), 'Retrieval: not in the top 8', '#f47230', '#ffffff'),
    (('date_check',), 'Retrieval: hidden by the date check', '#00b894', '#ffffff'),
    (('reader',), 'Reader: the memory was shown', '#f2a600', '#0b0b0b'),
    (('evicted', 'packing'), 'Evicted or did not fit', '#ee7fac', '#ffffff'))
NAMES_AT = -.88  # where setup names start, in widths of the first panel
BARS = (('r0_e0', 'Before: R0+E0', 'current system'), ('r1_e1', 'After: R1+E1', 'both fixes'))


def read(path: Path) -> list[dict]:
    with path.open(newline='') as handle:
        return list(csv.DictReader(handle))


def save(figure, path: Path) -> None:
    for suffix in ('.png', '.pdf'):
        # Fixed metadata, so drawing the same CSV again gives the same files.
        metadata = {'Software': None} if suffix == '.png' else {'CreationDate': None, 'ModDate': None}
        figure.savefig(path.with_suffix(suffix), dpi=300, facecolor=SURFACE, metadata=metadata)
        print(f'Wrote {path.with_suffix(suffix)}')
    plt.close(figure)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(f'Wrote {path}')


def clean(ax) -> None:
    ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=9)
    for side in ('top', 'right', 'left', 'bottom'):
        ax.spines[side].set_visible(False)


def accuracy_by_config(rows: list[dict], output_dir: Path) -> None:
    points = {(r['config'], r['measure']): r for r in rows}
    timelines = int(points['r0_e0', 'full_timeline']['timelines'])
    positions, headings, y, plotted = [], [], 0.0, []
    for title, configs in GROUPS:
        headings.append((y, title))
        y += .85
        for config, name, meaning in configs:
            positions.append((y, config, name, meaning))
            y += 1
        y += .35
    figure, axes = plt.subplots(1, 2, figsize=(12.6, 5.9), sharey=True, facecolor=SURFACE)
    figure.subplots_adjust(left=.3, right=.965, bottom=.135, top=.79, wspace=.1)
    for ax, (measure, title, detail) in zip(axes, PANELS, strict=True):
        for at, config, name, meaning in positions:
            r = points[config, measure]
            value, low, high = float(r['rate']), float(r['low']), float(r['high'])
            colour = FIXED if config == 'r1_e1' else CURRENT if config.endswith('r0_e0') else OTHER
            ax.barh(at, value, height=.62, color=colour, linewidth=0, zorder=2)
            ax.plot([low, high], [at, at], color=INK, linewidth=1.3, solid_capstyle='butt', zorder=3)
            ax.annotate(f'{value:.0%}', (max(value, high), at), xytext=(7, 0), textcoords='offset points', va='center',
                        fontsize=9.5, color=INK, fontweight='bold' if config in ('r0_e0', 'r1_e1') else 'normal')
            plotted.append({'config': config, 'levels': name, 'meaning': meaning, 'measure': measure,
                            'k': r['k'], 'n': r['n'], 'rate': r['rate'], 'low': r['low'], 'high': r['high']})
        ax.text(0, 1.055, title, transform=ax.transAxes, fontsize=12.5, fontweight='bold', va='bottom')
        ax.text(0, 1.045, detail, transform=ax.transAxes, fontsize=9, color=SECONDARY, va='top')
        ax.set_xlim(0, 1.09)
        ax.set_ylim(y - .75, -.15)  # the first config is at the top
        ax.xaxis.set_major_locator(FixedLocator([0, .25, .5, .75, 1]))
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.tick_params(axis='x', colors=SECONDARY)
        ax.grid(axis='x', color=GRID, linewidth=1)
        ax.set_yticks([])
        clean(ax)
    left = axes[0].get_yaxis_transform()  # x across the axes, y in rows
    for at, title in headings:
        axes[0].text(NAMES_AT, at + .12, title, transform=left, ha='left', va='center', fontsize=9.5, color=SECONDARY)
    for at, config, name, meaning in positions:
        bold = 'bold' if config in ('r0_e0', 'r1_e1') else 'normal'
        axes[0].text(NAMES_AT, at, name, transform=left, ha='left', va='center', fontsize=10, fontweight=bold)
        axes[0].text(-.02, at, meaning, transform=left, ha='right', va='center', fontsize=9, color=SECONDARY)
    figure.text(.02, .965, 'Accuracy on the trip timelines, by extraction and retrieval setup', fontsize=15,
                fontweight='bold', va='top')
    figure.text(.02, .905, 'Blue: both fixes. Dark gray: the current system. Light gray: single changes and other setups.',
                fontsize=9.5, color=SECONDARY, va='top')
    figure.text(.02, .022, f'{timelines} new timelines (ten scenarios), GLM 5.3 Flash, one run per setup. Lines: 95% bootstrap '
                'intervals over timelines.', fontsize=8, color=SECONDARY, va='bottom')
    save(figure, output_dir / 'accuracy_by_config')
    write_csv(output_dir / 'accuracy_by_config.csv', plotted)


def error_causes(rows: list[dict], output_dir: Path) -> None:
    counts = {(r['config'], r['step']): int(r['errors']) for r in rows if r['reading'] == 'single'}
    totals = {r['config']: int(r['all_errors']) for r in rows}
    figure, ax = plt.subplots(figsize=(12.6, 3.4), facecolor=SURFACE)
    figure.subplots_adjust(left=.15, right=.965, bottom=.24, top=.745)
    widest = max(totals.values()) or 1
    shown, plotted = [], []
    for at, (config, name, meaning) in enumerate(BARS):
        start = 0
        for steps, label, colour, text_colour in SEGMENTS:
            n = sum(counts[config, step] for step in steps)
            plotted.append({'config': config, 'steps': ' + '.join(steps), 'label': label, 'errors': n,
                            'all_errors': totals[config], 'share': round(n / totals[config], 4) if totals[config] else ''})
            if not n:
                continue
            # A white edge leaves the surface gap between segments.
            ax.barh(at, n, left=start, height=.5, color=colour, edgecolor=SURFACE, linewidth=1.5, zorder=2)
            if n / widest >= .035:  # room for the number
                ax.text(start + n / 2, at, str(n), ha='center', va='center', fontsize=10.5, color=text_colour,
                        fontweight='bold', zorder=3)
            if label not in [entry.get_label() for entry in shown]:
                shown.append(Patch(facecolor=colour, label=label))
            start += n
        ax.annotate(f'{totals[config]} errors', (start, at), xytext=(8, 0), textcoords='offset points', va='center',
                    fontsize=10.5, fontweight='bold', color=INK)
        ax.text(-.012, at - .1, name, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=10.5,
                fontweight='bold')
        ax.text(-.012, at + .16, meaning, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=9,
                color=SECONDARY)
    ax.set_xlim(0, widest * 1.1)
    ax.set_ylim(1.45, -.45)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
    ax.tick_params(axis='x', colors=SECONDARY)
    ax.grid(axis='x', color=GRID, linewidth=1)
    ax.set_yticks([])
    clean(ax)
    ax.set_xlabel('Errors (wrong during-trip probes and stale calls)', fontsize=9.5, color=SECONDARY, labelpad=6)
    figure.text(.02, .955, 'Where errors came from, before and after the fixes', fontsize=15, fontweight='bold', va='top')
    order = [label for _, label, _, _ in SEGMENTS]
    handles = sorted(shown, key=lambda patch: order.index(patch.get_label()))
    figure.legend(handles=handles, loc='upper left', bbox_to_anchor=(.012, .875), ncol=len(handles), frameon=False,
                  fontsize=9.5, handlelength=1.1, handleheight=1.1, columnspacing=1.8, labelcolor=INK)
    figure.text(.02, .02, 'Each error counts once, at the first step where the memory the reader needed was lost. '
                'Full-archive C2, one run per setup.', fontsize=8, color=SECONDARY, va='bottom')
    save(figure, output_dir / 'error_causes')
    write_csv(output_dir / 'error_causes.csv', plotted)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--configs', type=Path, required=True)
    parser.add_argument('--causes', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    plt.rcParams.update({'font.family': 'sans-serif', 'font.size': 9.5, 'pdf.fonttype': 42,
                         'font.sans-serif': ['Arial', 'Helvetica', 'DejaVu Sans'], 'text.color': INK,
                         'axes.edgecolor': AXIS, 'axes.labelcolor': SECONDARY})
    args.output_dir.mkdir(parents=True, exist_ok=True)
    accuracy_by_config(read(args.configs), args.output_dir)
    error_causes(read(args.causes), args.output_dir)


if __name__ == '__main__':
    main()
