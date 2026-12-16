"""Validate and summarize saved DABstep scores without data, Docker or an API.

Usage: python -m scripts.analyze_report reports/dabstep_a1_dev10_20261207.json
Outputs CSV to stdout; unknown token totals remain empty, never zero.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys


def summarize(report):
    """Recompute metrics from every scored attempt and check saved denominators.

    Conditions must contain identical task IDs. Duplicate attempts, malformed
    metrics and missing rows are errors, rather than silently selected trials.
    This validates report consistency, not raw-trace provenance or scorer truth.
    """
    if not isinstance(report, dict) or report.get('benchmark') != 'DABstep':
        raise ValueError('Expected a DABstep report')
    scores = report.get('scores')
    if not isinstance(scores, list) or not scores:
        raise ValueError('Expected nonempty scores; unscored runs are unsupported')
    groups = {}
    for row in scores:
        if not isinstance(row, dict):
            raise ValueError('Each score must be an object')
        arch, task_id = row.get('architecture'), row.get('task_id')
        if not isinstance(arch, str) or not arch or not isinstance(task_id, str) or not task_id:
            raise ValueError('Each score needs string architecture and task_id')
        group = groups.setdefault(arch, {})
        if task_id in group:
            raise ValueError(f'Duplicate attempt: {arch}/{task_id}')
        group[task_id] = row
        for key in ('correct', 'completed'):
            if type(row.get(key)) is not bool:
                raise ValueError(f'{arch}/{task_id}: {key} must be boolean')
        if row['correct'] and not row['completed']:
            raise ValueError('A failed attempt cannot be correct')
        for key in ('llm_calls', 'execution_calls', 'latency_seconds'):
            value = row.get(key)
            if (type(value) not in (int, float) or not math.isfinite(value) or value < 0
                    or (key != 'latency_seconds' and type(value) is not int)):
                raise ValueError(f'{arch}/{task_id}: invalid {key}')
        usage = row.get('usage')
        if not isinstance(usage, dict):
            raise ValueError('Each score needs usage metadata')
        for value in usage.values():
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError('Token usage must be a nonnegative integer or null')
    saved = report.get('summary')
    if not isinstance(saved, dict) or set(saved) != set(groups):
        raise ValueError('Summary architectures do not match scores')
    expected = set(next(iter(groups.values())))
    if 'task_ids' in report:
        ids = report['task_ids']
        if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
            raise ValueError('task_ids must be a list of strings')
        if len(ids) != len(set(ids)) or set(ids) != expected:
            raise ValueError('Selected task IDs do not match scored attempts')
    output = []
    for arch, group in sorted(groups.items()):
        if set(group) != expected:
            raise ValueError('Architecture task sets differ')
        rows = list(group.values())
        correct = sum(r['correct'] for r in rows)
        if not isinstance(saved[arch], dict) or saved[arch].get('total') != len(rows) or saved[arch].get('correct') != correct:
            raise ValueError(f'{arch}: saved counts disagree with scored attempts')
        tokens = [r['usage'].get('total_tokens') for r in rows]
        output.append(dict(
            architecture=arch, correct=correct, total=len(rows), accuracy=correct / len(rows),
            completed=sum(r['completed'] for r in rows),
            model_calls=sum(r['llm_calls'] for r in rows),
            execution_calls=sum(r['execution_calls'] for r in rows),
            total_tokens=sum(tokens) if all(t is not None for t in tokens) else None,
            token_coverage=sum(t is not None for t in tokens) / len(rows),
            latency_seconds=sum(r['latency_seconds'] for r in rows),
        ))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    try:
        rows = summarize(json.loads(args.report.read_text(encoding='utf-8')))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
