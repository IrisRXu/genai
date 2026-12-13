"""Summarize the archived development comparison without live run artifacts."""
import csv
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / 'reports/dabstep_development_comparison.csv'


def main():
    with REPORT.open(newline='', encoding='utf-8') as handle:
        rows = {row['condition']: row for row in csv.DictReader(handle)}
    print('| Condition | Correct | Completed | Calls | Tokens | Total seconds | Est. USD/correct |')
    print('|---|---:|---:|---:|---:|---:|---:|')
    for name, row in rows.items():
        tokens = f"{int(row['tokens']):,}"
        if row['token_precision'] == 'rounded':
            tokens = '~' + tokens
        cost = f"${float(row['estimated_usd_per_correct']):.3f}" if row['estimated_usd_per_correct'] else '—'
        print(f"| {name} | {row['correct']}/{row['total']} | {row['completed'] or '—'} "
              f"| {row['calls']} | {tokens} | {row['seconds'] or '—'} | {cost} |")
    base, memory = rows['A2'], rows['A2+memory']
    token_increase = 100 * (int(memory['tokens']) / int(base['tokens']) - 1)
    answer_change = int(memory['correct']) - int(base['correct'])
    call_change = int(memory['calls']) - int(base['calls'])
    print(f'\nA2 with memory vs. A2: {answer_change:+d} correct, '
          f'{call_change:+d} calls, {token_increase:+.1f}% tokens.')


if __name__ == '__main__':
    main()
