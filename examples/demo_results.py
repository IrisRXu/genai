"""Build the demo tables and estimate a 420-task expansion from the frozen pilot."""
import json
from collections import Counter
from pathlib import Path
from statistics import mean
from evaluation.dabstep_dataset import load_tasks

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / 'result/dabstep'
DEV = {'A1':'dev10-a1-a2-a3','A2':'dev10-evidence-v3-A2','A2+memory':'demo-A2-memory',
       'A4':'dev10-evidence-v3-A4','A4+memory':'demo-A4-memory','A5+memory':'demo-A5-memory'}
PILOT = {k:'demo-pilot-'+k.replace('+','-') for k in list(DEV)[:5]}
PILOT['A1'] = 'manipulation30-baselines'


def read(path):
    return json.loads(path.read_text())


def usd(usage):
    return (.30 * usage['input_tokens'] + 2.50 * (usage['output_tokens'] + (usage.get('thinking_tokens') or 0))) / 1e6


def make():
    levels = {k:v.level for k,v in load_tasks().items()}
    out = ['# DABstep demo results', '', '## Labeled development tasks', '',
           '| Condition | Easy | Hard | Correct | Completed | Calls | Tokens | Seconds | Est. USD/correct |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    solved = {}
    for name, directory in DEV.items():
        arch = name.split('+')[0]
        rep = read(RUNS/directory/'report.json')
        s = rep['summary'][arch]
        hits = {str(r['task_id']) for r in rep['scores'] if r['architecture']==arch and r['correct']}
        solved[name] = hits
        splits = [f'{sum(levels[i]==l for i in hits)}/{sum(v==l for v in levels.values())}' for l in ('easy','hard')]
        cost = (f"${usd(s['usage'])/len(hits):.3f}" if hits else '—')
        out.append(f"| {name} | {' | '.join(splits)} | {len(hits)}/10 | {s['completed']} | {s['model_calls']} | {s['usage']['total_tokens']:,} | {s['latency_seconds']:.0f} | {cost} |")
    out += ['', 'Each condition ran once per task. Development cases informed design. Small paired differences are exploratory.', '',
            '| Change | Newly correct IDs | Newly incorrect IDs |','|---|---|---|']
    for a,b in [('A2','A2+memory'),('A2','A4'),('A4','A4+memory'),('A4+memory','A5+memory')]:
        out.append(f"| {a} → {b} | {', '.join(sorted(solved[b]-solved[a])) or '—'} | {', '.join(sorted(solved[a]-solved[b])) or '—'} |")
    out += ['', '## Frozen manipulation pilot and expansion estimate','',
            '| Condition | Completed / attempted | Input tokens | Output tokens | Pilot USD | Remaining USD | Serial hours remaining |',
            '|---|---:|---:|---:|---:|---:|---:|']
    rem = Counter(t['level'] for t in read(ROOT/'experiments/dabstep_remaining420.json')['tasks'])
    total = hours = 0
    for name,directory in PILOT.items():
        a = name.split('+')[0]
        tasks = read(ROOT/'experiments/dabstep_manipulation30.json')['tasks']
        rows = [(t['level'],read(RUNS/directory/f"{a}-q{t['task_id']}.json")['result']) for t in tasks]
        cost = sum(rem[l]*mean(usd(r['usage']) for lv,r in rows if lv==l) for l in rem)
        time = sum(rem[l]*mean(r['latency_seconds'] for lv,r in rows if lv==l) for l in rem)/3600
        total += cost
        hours += time
        inp,output = [sum(r['usage'][k] for _,r in rows) for k in ('input_tokens','output_tokens')]
        out.append(f"| {name} | {sum(r['status']=='completed' for _,r in rows)}/30 | {inp:,} | {output:,} | ${sum(usd(r['usage']) for _,r in rows):.2f} | ${cost:.2f} | {time:.2f} |")
    out += ['', f'Five remaining runs together project to **${total:.2f} and {hours:.1f} serial hours**. Pilot accuracy is withheld. Estimates weight Easy and Hard separately. The pilot excluded lookup questions and is not representative within every stratum.',
            '', 'Estimates use uncached global standard Gemini 3.5 Flash-Lite text rates of $0.30/M input and $2.50/M output. Actual billing, caching, rate limits and run time can differ. [Google pricing](https://cloud.google.com/model-garden/pricing).']
    return '\n'.join(out)+'\n'


if __name__ == '__main__':
    try:
        print(make(), end='')
    except FileNotFoundError as exc:
        raise SystemExit(
            f'Saved run artifact unavailable: {exc.filename}. '
            'See docs/tutorial.md for the archive requirements and offline summary.'
        ) from None
