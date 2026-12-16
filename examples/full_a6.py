"""Run the full A6 tool condition in resumable, disjoint batches."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import hashlib
import time
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from agents.dabstep_verification import verify_evidence
from examples import run_dabstep
from core.llm import VertexModelClient
from examples.demo_results import ROOT, RUNS, read
from examples.run_dabstep import digest

SELECTION = ROOT / 'experiments/dabstep_full450.json'
OUT = RUNS / 'full-A6-memory-tools-v1'
CONDITION = 'A6+memory+domain-tools'
SNAPSHOT = '8a81ba1299d9555c990083a29eb77d8da3c37b966ea7da1ec3fe12387dbec65e'
IMAGE = 'sha256:cff02fef8d28dac9b9aad96ef61d75ec4dedff4a0a6262ddd2738a66fbaf1db7'
BATCHES = 18


def pace(throttled=False):
    """Space request starts across new workers without serializing model responses."""
    with (OUT/'pacing.json').open('a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        raw = f.read()
        last, interval = json.loads(raw) if raw else (0, 2.0)
        if throttled:
            interval = min(6.0, interval * 1.4)
        else:
            time.sleep(max(0, last + interval - time.time()))
            last = time.time()
            interval = max(1.0, interval * .98)
        f.seek(0)
        f.truncate()
        json.dump([last, interval], f)


class PacedClient(VertexModelClient):
    def generate(self, *args, **kwargs):
        for delay in (0, 10, 20, 40, 80, 120, 180, 240):
            if delay:
                print(f'Provider 429; retrying the same request in {delay}s', flush=True)
                time.sleep(delay)
            pace()
            result = super().generate(*args, **kwargs)
            if '429 RESOURCE_EXHAUSTED' not in str(result.error):
                return result
            pace(throttled=True)
        raise SystemExit('Persistent provider throttling, checkpoint preserved')


def partition(selection):
    ids = selection['task_ids']
    if (selection['split'] != 'default' or len(ids) != 450 or len(set(ids)) != 450
            or ids != [t['task_id'] for t in selection['tasks']]):
        raise ValueError('Expected the complete frozen selection in benchmark order')
    return [ids[i::BATCHES] for i in range(BATCHES)]


def directory(i):
    return OUT / f'shard-{i:02}'


def worker(i, ids):
    args = ['run_dabstep', '--architecture', 'A6', '--domain-tools', '--memory-snapshot',
            str(ROOT/'memory/snapshots'/SNAPSHOT), '--sandbox-image', IMAGE,
            '--selection', str(SELECTION), '--task-id', *ids, '--output-dir', str(directory(i))]
    with patch.object(sys, 'argv', args), patch.object(run_dabstep, 'VertexModelClient', PacedClient):
        run_dabstep.main()


def launch(i):
    with (OUT/f'worker-{i:02}.log').open('a') as log:
        subprocess.run([sys.executable, '-m', 'examples.full_a6', '--batch', str(i)],
                       cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
    print(f'Batch {i} finished', flush=True)


def assemble(selection, batches):
    rows, statuses, usage = {}, Counter(), Counter()
    calls = executions = 0
    levels = {r['task_id']: r['level'] for r in selection['tasks']}
    complete = Counter()
    for i, ids in enumerate(batches):
        folder = directory(i)
        m = read(folder/'run_manifest.json')
        if (m['task_ids'] != ids or m['selection'] != selection or m['split'] != 'default'
                or m['conditions'] != {'A6': CONDITION} or m['image_id'] != IMAGE
                or m['memory']['snapshot_id'] != SNAPSHOT or m['labels_sha256'] is not None):
            raise ValueError(f'Unexpected settings in {folder}')
        settings = {k: v for k, v in m.items() if k not in ('task_ids','run_order','task_packets')}
        if i == 0:
            baseline = settings
        elif settings != baseline:
            raise ValueError(f'Inconsistent settings in {folder}')
        for task in ids:
            x = read(folder/f'A6-q{task}.json')
            if (task in rows or x['task_id'] != task or x['condition'] != CONDITION
                    or x['architecture'] != 'A6' or x['memory'] != m['memory']
                    or x['task_packet_sha256'] != hashlib.sha256(m['task_packets'][task].encode()).hexdigest()):
                raise ValueError(f'Invalid artifact for {task}')
            r = x['result']
            if r['llm_calls'] > 6 or r['execution_calls'] > 5:
                raise ValueError(f'Budget exceeded for {task}')
            statuses[r['status']] += 1
            calls += r['llm_calls']
            executions += r['execution_calls']
            usage.update({k:v for k,v in r['usage'].items() if v is not None})
            answer = '__NO_AGENT_ANSWER__'
            if r['status'] == 'completed':
                answer = r['answer']
                term = r['trace'][-1]['data']
                obs = next(e['data'] for e in r['trace'] if e['kind']=='execution'
                           and e['step']==term['execution_step'] and e['data']['role']==term['source'])
                if not isinstance(answer, str) or not verify_evidence(answer, obs).passed:
                    raise ValueError(f'Unsupported answer for {task}')
                complete[levels[task]] += 1
            rows[task] = {'task_id':task,'agent_answer':answer}
    if set(rows) != set(levels):
        raise ValueError('Incomplete coverage')
    payload = ''.join(json.dumps(rows[t])+'\n' for t in selection['task_ids'])
    output = OUT/'submission.jsonl'
    if output.exists() and output.read_text() != payload:
        raise ValueError('Existing submission differs')
    if not output.exists():
        tmp = OUT/'submission.tmp'
        tmp.write_text(payload)
        tmp.rename(output)
    summary = dict(condition=CONDITION, total=len(rows), statuses=statuses, completed_by_level=complete,
                   accuracy=None, model_calls=calls, execution_calls=executions, known_usage=usage,
                   submission_sha256=digest(output))
    (OUT/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(summary, output, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, choices=range(1,7), default=1)
    parser.add_argument('--batch', type=int, choices=range(BATCHES))
    parser.add_argument('--assemble-only', action='store_true')
    args = parser.parse_args()
    selection = read(SELECTION)
    batches = partition(selection)
    if args.batch is not None:
        return worker(args.batch, batches[args.batch])
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not args.assemble_only:
            print(f'Running {len(batches)} batches on {args.workers} workers in {OUT}',flush=True)
            with ThreadPoolExecutor(args.workers) as pool:
                list(pool.map(launch, range(len(batches))))
        assemble(selection, batches)


if __name__ == '__main__':
    main()
