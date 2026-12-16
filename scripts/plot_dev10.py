"""Build the development comparison from the same rows as the report."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

REPORTS = Path(__file__).resolve().parents[1] / 'reports'


def plot(rows):
    out = REPORTS / 'dev10-figures'
    out.mkdir(exist_ok=True)
    names = [r['condition'].replace('+memory', ' + memory').replace('+domain-tools', ' + tools')
             for r in rows]
    columns = [
        ('Accuracy', 'accuracy', [100*int(r['correct'])/int(r['total']) for r in rows], '.0f', '%'),
        ('Model calls', 'calls', [int(r['calls']) for r in rows], 'd', ''),
        ('Tokens', 'tokens', [int(r['tokens']) for r in rows], ',d', ''),
    ]
    sns.set_theme(style='whitegrid', font='DejaVu Sans')
    colors = ['#167668' if name.endswith('tools') else '#35668A' for name in names]
    with plt.rc_context({'svg.hashsalt': 'dabstep'}):
        fig, axes = plt.subplots(1, 3, figsize=(14, 5), sharey=True, layout='constrained')
        fig.suptitle('DABstep · 10 development questions', weight='bold')
        for panel, (title, filename, values, fmt, unit) in zip(axes, columns):
            single, standalone = plt.subplots(figsize=(7, 5), layout='constrained')
            for ax in (panel, standalone):
                bars = ax.barh(names, values, color=colors, height=.64)
                ax.bar_label(bars, labels=[format(v, fmt)+unit for v in values], padding=5, fontsize=10)
                ax.set_xlim(0, 100 if unit else max(values)*1.32)
                ax.set_title(title, loc='left', weight='bold')
                ax.grid(False)
                ax.xaxis.set_visible(False)
                sns.despine(ax=ax, left=True, bottom=True)
            standalone.invert_yaxis()
            single.savefig(out / f'{filename}.png', dpi=180)
            plt.close(single)
        axes[0].invert_yaxis()
        svg = out / 'dev10-comparison.svg'
        fig.savefig(svg, metadata={'Date': None})
        svg.write_text(''.join(line.rstrip() + '\n' for line in svg.read_text().splitlines()))
        fig.savefig(out / 'dev10-comparison.png', dpi=180)
        plt.close(fig)


if __name__ == '__main__':
    with (REPORTS / 'dabstep_development_comparison.csv').open() as f:
        plot(list(csv.DictReader(f)))
