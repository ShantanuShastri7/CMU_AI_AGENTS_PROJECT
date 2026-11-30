"""Phase 4's stories: the retention suite's generator with fresh settings.

The scenarios, messages, timing and five probes are the retention suite's (Raj's). New here are the
cities, pet names, years, seeds and ids. None of the cities or pet names are in his splits or in
phase 2's or phase 3's. The ids are hashes: his name the scenario, and every record shown to the
reader carries its message id.

    python3 -m memory_canvas.pipeline_suite prepare --split fresh-development --per-scenario 2 --output PATH
    python3 -m memory_canvas.pipeline_suite prepare --split fresh-test --per-scenario N --output PATH
    python3 -m memory_canvas.pipeline_suite subset --data PATH --seed 20261130 --output PATH
"""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

from .data import load_histories, write_histories
from .freshness_suite import story_subset
from .retention_suite import SplitSettings, build_histories
from .types import History, digest

FRESH_SPLITS = {
    'fresh-development': {
        'seed': 5768, 'start': date(2032, 1, 1), 'several_wordings': False,
        'places': ('Altoona', 'Elmira', 'Joplin', 'Laramie', 'Nashua', 'Pueblo', 'Saginaw', 'Utica'),
        'names': ('Copper', 'Echo', 'Pretzel', 'Willow'),
    },
    'fresh-test': {
        'seed': 6768, 'start': date(2033, 4, 1), 'several_wordings': True,
        'places': ('Abilene', 'Alexandria', 'Annapolis', 'Appleton', 'Augusta', 'Bangor', 'Biloxi', 'Bridgeport',
                   'Burlington', 'Casper', 'Charleston', 'Charlottesville', 'Chula Vista', 'Dubuque', 'Eugene',
                   'Fort Smith', 'Grand Forks', 'Great Falls', 'Hattiesburg', 'Helena', 'Irvine', 'Ithaca',
                   'Kalispell', 'La Crosse', 'Lafayette', 'Lake Charles', 'Montgomery', 'Morgantown',
                   'Myrtle Beach', 'Oshkosh', 'Rapid City', 'San Antonio', 'San Francisco', 'Scottsdale',
                   'Spartanburg', 'Terre Haute', 'Traverse City', 'Tuscaloosa', 'Wilmington', 'Youngstown'),
        'names': ('Basil', 'Bramble', 'Dune', 'Fig', 'Marble', 'Rolo', 'Skipper', 'Thistle'),
    },
}


def opaque_id(split: str, scenario: str, replica: int) -> str:
    return 'pf-' + digest(['pipeline_fix', split, scenario, replica])[:12]


def build_fresh(split: str, per_scenario: int) -> list[History]:
    if per_scenario < 1:
        raise ValueError('per_scenario must be positive')
    return build_histories(split, SplitSettings(**FRESH_SPLITS[split], per_scenario=per_scenario,
                                                timeline_id=opaque_id))


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare')
    prepare.add_argument('--split', choices=FRESH_SPLITS, required=True)
    prepare.add_argument('--per-scenario', type=int, required=True)
    prepare.add_argument('--output', type=Path, required=True)
    subset = sub.add_parser('subset')
    subset.add_argument('--data', type=Path, required=True)
    subset.add_argument('--seed', type=int, required=True)
    subset.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == 'prepare':
        write_histories(build_fresh(args.split, args.per_scenario), args.output,
                        {'generator': 'pipeline_suite', 'split': args.split, 'per_scenario': args.per_scenario})
        histories = load_histories(args.output)
        print(f'Prepared {len(histories)} timelines and {sum(len(h.questions) for h in histories)} probes, '
              f'dataset_sha256 {digest([h.to_dict() for h in histories])}')
    else:
        chosen = story_subset(load_histories(args.data), args.seed)
        args.output.write_text(json.dumps(chosen, indent=2) + '\n')
        print(f"Chose {len(chosen['history_ids'])} timelines and {len(chosen['question_ids'])} probes")


if __name__ == '__main__':
    main()
