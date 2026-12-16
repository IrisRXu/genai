"""Rebuild final DABstep tables and plots from versioned, offline inputs."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from evaluation.dabstep_dataset import ROOT as DATA, load_tasks
from evaluation.dabstep_evaluator import score

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports'
INPUTS = REPORTS / 'inputs'
FULL = ('A1', 'A2+memory', 'A4+memory', 'A6+memory+domain-tools')
DEV = ('A1', 'A2', 'A2+memory', 'A3', 'A4', 'A4+memory', 'A5+memory',
       'A6+memory', FULL[-1])


def json_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def cost(usage):
    """Estimated uncached USD at the report's rates, including thinking tokens."""
    output = usage['output_tokens'] + (usage.get('thinking_tokens') or 0)
    return (.30 * usage['input_tokens'] + 2.50 * output) / 1_000_000


def development(attempts):
    tasks = load_tasks()
    labels = {r['task_id']: r for r in json_lines(DATA / 'labels/dev.jsonl')}
    groups = {name: {} for name in DEV}
    for row in attempts:
        name, task = row['condition'], row['task_id']
        if name not in groups or task not in tasks or task in groups[name]:
            raise ValueError(f'Unexpected or duplicate attempt: {name}, {task}')
        groups[name][task] = row

    for name, group in groups.items():
        if group.keys() != tasks.keys():
            raise ValueError(f'Incomplete dev coverage for {name}')
        hits = Counter()
        for task, row in group.items():
            result = score(task, row['answer'], labels[task], completed=row['status'] == 'completed')
            if result['correct']:
                hits[tasks[task].level] += 1
        rows = group.values()
        levels = Counter(t.level for t in tasks.values())
        correct = sum(hits.values())
        yield dict(condition=name, correct=correct, total=len(tasks),
                   easy_correct=hits['easy'], easy_total=levels['easy'],
                   hard_correct=hits['hard'], hard_total=levels['hard'],
                   completed=sum(r['status'] == 'completed' for r in rows),
                   calls=sum(r['llm_calls'] for r in rows),
                   tokens=sum(r['total_tokens'] for r in rows), token_precision='exact',
                   seconds=round(sum(r['latency_seconds'] for r in rows)),
                   estimated_usd_per_correct=f'{sum(map(cost, rows))/correct:.3f}' if correct else '')


def recover_count(percent, total):
    """Require a unique integer count consistent with the two-decimal score."""
    matches = [k for k in range(total + 1) if f'{100*k/total:.2f}' == percent]
    if len(matches) != 1:
        raise ValueError(f'Cannot recover count for {percent}% of {total}')
    return matches[0]


def benchmark():
    selection = json.loads((ROOT / 'experiments/dabstep_full450.json').read_text())
    tasks = selection['tasks']
    levels = Counter(t['level'] for t in tasks)
    if levels != {'easy': 72, 'hard': 378} or len({t['task_id'] for t in tasks}) != 450:
        raise ValueError('Invalid full benchmark selection')
    with (INPUTS / 'leaderboard.csv').open() as f:
        rows = list(csv.DictReader(f))
    if tuple(r['condition'] for r in rows) != FULL:
        raise ValueError('Expected four distinct leaderboard conditions in report order')
    for row in rows:
        for level, size in levels.items():
            row[level + '_correct'] = recover_count(row[level + '_percent'], size)
            row[level + '_total'] = size
        correct = row['easy_correct'] + row['hard_correct']
        yield dict(**row, correct=correct, total=len(tasks),
                   overall_percent=f'{100*correct/len(tasks):.2f}')


def write_csv(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def build(tables_only=False):
    dev = list(development(json_lines(INPUTS / 'dev_predictions.jsonl')))
    full = list(benchmark())
    write_csv(REPORTS / 'dabstep_development_comparison.csv', dev)
    write_csv(REPORTS / 'dabstep_full_comparison.csv', full)
    for row in full:
        print(f"{row['condition']:24} {row['correct']}/{row['total']}  {row['overall_percent']}%")
    usage = json.loads((INPUTS / 'a6_usage.json').read_text())
    print(f"A6 completed {usage['statuses']['completed']}/{usage['total']}, "
          f"{usage['model_calls']:,} calls, estimated USD {cost(usage['known_usage']):.2f}")
    if not tables_only:
        from figures.full_accuracy import plot as full_plot
        from scripts.plot_dev10 import plot as dev_plot
        full_plot(full)
        dev_plot(dev)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tables-only', action='store_true', help='Use only the Python standard library')
    build(parser.parse_args().tables_only)
