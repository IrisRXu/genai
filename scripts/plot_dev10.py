"""Generate three Seaborn charts from paired public development runs."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.ticker import FuncFormatter

root = Path(__file__).resolve().parents[1]
out = root / 'reports/dev10-figures'
out.mkdir(exist_ok=True)
runs = [
    ('One-shot Python', 'dev10-a1-a2-a3', 'A1'),
    ('ReAct', 'dev10-evidence-v3-A2', 'A2'),
    ('ReAct + memory', 'demo-A2-memory', 'A2'),
    ('ReAct with inline planning', 'dev10-evidence-v3-A3', 'A3'),
    ('Dedicated planner + ReAct', 'dev10-evidence-v3-A4', 'A4'),
    ('Dedicated planner + ReAct + memory', 'demo-A4-memory', 'A4'),
    ('Planner + ReAct + verifier + memory', 'demo-A5-memory', 'A5'),
]
values = []
ids = None
for name, directory, arch in runs:
    report = json.loads((root/'result/dabstep'/directory/'report.json').read_text())
    s = report['summary'][arch]
    task_ids = {r['task_id'] for r in report['scores'] if r['architecture']==arch}
    assert report['split']=='dev' and len(task_ids)==s['total']==10 and (ids is None or ids==task_ids)
    ids = task_ids
    values.append((100*s['correct']/s['total'], s['model_calls'], s['usage']['total_tokens']))

sns.set_theme(style='whitegrid', font='DejaVu Sans')
names = [r[0] for r in runs]
labels = [n.replace(' + ReAct +', ' + ReAct\n+').replace(' + verifier +', ' + verifier\n+') for n in names]
fig, axes = plt.subplots(1, 3, figsize=(17, 6.4), layout='constrained')
fig.suptitle('DABstep preliminary results · 10 development questions', fontsize=20, weight='bold')
for i, (ax, title, limit, ticks) in enumerate(zip(
        axes, ['Accuracy', 'Total model calls', 'Total tokens'],
        [100, 60, 850000], [range(0, 101, 20), range(0, 61, 10), range(0, 800001, 200000)])):
    vals = [row[i] for row in values]
    sns.barplot(x=names, y=vals, order=names, color='#49758a', errorbar=None, ax=ax, width=.72)
    for bar, name, val in zip(ax.patches, names, vals):
        bar.set_facecolor('#00796a' if name == 'ReAct + memory' else '#49758a')
        label = [f'{val:.0f}%', f'{val:.0f}', f'{val / 1000:.0f}k'][i]
        ax.annotate(label, (bar.get_x() + bar.get_width()/2, val), xytext=(0, 4),
                    textcoords='offset points', ha='center', fontsize=10)
    ax.set(ylim=(0, limit), yticks=list(ticks), xlabel='', ylabel='')
    ax.set_title(title, fontsize=15, weight='bold', pad=12)
    ax.set_xticks(range(len(names)), labels, rotation=40, ha='right', rotation_mode='anchor', fontsize=10)
    if i == 0:
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:.0f}%'))
    elif i == 2:
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v/1000:g}k' if v else '0'))
    ax.grid(axis='x', visible=False)
    sns.despine(ax=ax, left=True)
for ext in ('png', 'svg'):
    fig.savefig(out / ('dev10-comparison.' + ext), dpi=180, facecolor='white')
plt.close(fig)
