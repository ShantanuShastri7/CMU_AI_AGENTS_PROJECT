"""Print the Step 1 tables as Markdown from error_attribution.json, its CSV and extraction_details.json.

    python3 scripts/attribution_tables.py
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / 'results/freshness'
LABEL = {'C2': 'Full archive, C2', 'C2_pending_active': '2,400 bytes, C2_pending_active'}
STEP = {'extraction': 'not extracted as one record', 'evicted': 'evicted', 'date_check': "hidden by C2's date check",
        'ranking': 'not in the top 8', 'packing': 'did not fit', 'reader': 'shown (reader error)'}


def row(cells):
    return '| ' + ' | '.join(map(str, cells)) + ' |'


def share(k, n):
    return f'{k} ({100 * k / n:.1f}%)' if n else '–'


def cause_table(result, reading):
    runs = [*result['runs'].items(), ('both', result['pooled'])]
    print(row(['', *[LABEL.get(name, 'Both') for name, _ in runs]]))
    print(row(['---'] * (len(runs) + 1)))
    print(row(['Errors', *[r['errors'] for _, r in runs]]))
    print(row(['Wrong during-trip / stale calls / both at once',
               *[f"{r['wrong_during']} / {r['stale_calls']} / {r['both']}" for _, r in runs]]))
    for step in ('extraction', 'evicted', 'ranking', 'date_check', 'packing', 'reader'):
        counts = [r[reading]['by_step'].get(step, 0) for _, r in runs]
        if not any(counts):
            continue
        cause = {'extraction': 'Extraction', 'evicted': 'Storage', 'reader': '**Reader**'}.get(step, 'Retrieval')
        print(row([f'{cause}: {STEP[step]}', *[share(k, r['errors']) for k, (_, r) in zip(counts, runs)]]))
    print(row(['**Reader errors, by this definition**',
               *[f"**{share(r[reading]['reader_errors'], r['errors'])}**" for _, r in runs]]))
    print()


def main():
    result = json.loads((HERE / 'error_attribution.json').read_text())
    details = json.loads((HERE / 'extraction_details.json').read_text())
    errors = list(csv.DictReader((HERE / 'error_attribution.csv').open()))
    print("### Errors by cause: the brief's definition (one record must hold the city and the dates)\n")
    cause_table(result, 'single')
    print('### Errors by cause: the city and dates may be split over records from one message\n')
    cause_table(result, 'combined')
    print('### Was the city in the memory shown? (during-trip probes whose answer is a city)\n')
    print(row(['', 'City shown: right / probes', 'City not shown: right / probes',
               'Questions matching no stored memory', 'Probes with more than 8 keys']))
    print(row(['---'] * 5))
    for name, run in result['runs'].items():
        c = run['context']
        shown, hidden = (c['during_probes_with_a_city_answer'][k] for k in ('city shown', 'city not shown'))
        n = c['action_probes']
        print(row([LABEL[name], f"{shown['right']}/{shown['probes']}", f"{hidden['right']}/{hidden['probes']}",
                   f"{c['probes_whose_question_matches_no_stored_memory']}/{n} "
                   f"({100 * c['probes_whose_question_matches_no_stored_memory'] / n:.0f}%)",
                   f"{c['probes_with_more_keys_than_top_k']}/{n}"]))
    print('\n### How each trip was stored, and whether the during-trip probe was right\n')
    print(row(['', *[LABEL[name] for name in details]]))
    print(row(['---'] * (len(details) + 1)))
    for kind in next(iter(details.values())):
        print(row([kind.capitalize(), *[f"{d[kind]['right']}/{d[kind]['probes']}" for d in details.values()]]))
    print('\n### Stale calls: the shown record that named the old city\n')
    print(row(['Story and probe', 'Store', 'Searched', 'Record shown that names the old city', 'Its end date',
               'Needed memory']))
    print(row(['---'] * 6))
    for r in errors:
        if r['stale_call'] == 'True':
            records = '; '.join(x.strip() for x in r['old_city_records_shown'].split('||')).replace(' | ', ' / ')
            print(row([r['question_id'].removeprefix('test-'), LABEL[r['condition']].split(',')[0],
                       r['predicted'].partition(': ')[2], records, r['old_city_end_date'], STEP[r['step']]]))
    print()
    for name, run in [*result['runs'].items(), ('both', result['pooled'])]:
        print(f"- {LABEL.get(name, 'Both')}: end date on the record naming the old city: "
              f"{run['stale_calls_by_old_city_end_date']}; a shown record named the relevant city in "
              f"{run['city_named_in_anything_shown']} of {run['errors']} errors.")


if __name__ == '__main__':
    main()
