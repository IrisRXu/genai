"""Run one frozen expansion condition with disjoint, resumable worker shards."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
from examples.demo_results import ROOT, RUNS, PILOT, read
from examples.assemble_dabstep import assemble
import json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('condition', choices=PILOT)
    p.add_argument('--workers', type=int, choices=(1,2,3), default=1)
    args = p.parse_args()
    selection = ROOT/'experiments/dabstep_remaining420.json'
    ids = read(selection)['task_ids']
    folder = RUNS/('expand-'+args.condition.replace('+','-'))
    folder.mkdir(exist_ok=True)
    layout = folder/'layout.json'
    partitions = [ids[i::args.workers] for i in range(args.workers)]
    if layout.exists() and read(layout)!=partitions:
        p.error('Worker layout differs from earlier run')
    if not layout.exists():
        with layout.open('x') as f:
            json.dump(partitions,f)
    def worker(item):
        index, tasks = item
        directory = folder/f'shard-{index:02}'
        command = [sys.executable,'-m','examples.run_dabstep','--architecture',args.condition.split('+')[0],
                   '--selection',str(selection),'--task-id',*tasks,'--output-dir',str(directory),
                   '--sandbox-image','sha256:cff02fef8d28dac9b9aad96ef61d75ec4dedff4a0a6262ddd2738a66fbaf1db7']
        if '+' in args.condition:
            command += ['--memory-snapshot', str(ROOT/'memory/snapshots/8a81ba1299d9555c990083a29eb77d8da3c37b966ea7da1ec3fe12387dbec65e')]
        with (folder/f'worker-{index}.log').open('a') as log:
            subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(worker,enumerate(partitions)))
    rows = assemble(args.condition,folder)
    output = folder/'submission.jsonl'
    content = ''.join(json.dumps(row)+'\n' for row in rows)
    if output.exists() and output.read_text()!=content:
        raise ValueError('Existing submission differs')
    if not output.exists():
        with output.open('x') as f:
            f.write(content)
    print(f'{len(rows)} unique predictions ready at {output}',flush=True)


if __name__=='__main__':
    main()
