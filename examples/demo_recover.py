"""Recover Vertex 429 attempts only. Preserve original trials and stop on persistent throttling."""
import argparse
from pathlib import Path
import sys
import time
from unittest.mock import patch

from core.llm import VertexModelClient
from examples import run_dabstep
from examples.assemble_dabstep import assemble
from examples.demo_results import RUNS, ROOT, read
import json


def is_quota(result):
    return result['status']=='model_error' and any(
        '429 RESOURCE_EXHAUSTED' in str(e['data'].get('error',''))
        for e in result['trace'] if e['kind']=='model')


class PacedClient(VertexModelClient):
    def generate(self,*args,**kwargs):
        for delay in (0, 30, 90, 180):
            if delay:
                print(f'Provider 429; retrying the same request in {delay}s',flush=True)
                time.sleep(delay)
            result=super().generate(*args,**kwargs)
            if '429 RESOURCE_EXHAUSTED' not in str(result.error):
                return result
        raise SystemExit('Persistent Vertex 429 at reduced concurrency. No further tasks dispatched.')


def recover(condition):
    folder=RUNS/('expand-'+condition.replace('+','-'))
    archive=folder/'provider-interruption'
    archive.mkdir(exist_ok=True)
    output=folder/'submission.jsonl'
    if output.exists() and not (archive/output.name).exists():
        output.rename(archive/output.name)
    arch=condition.split('+')[0]
    shards=sorted(folder.glob('shard-*'))
    # First remove every 429 checkpoint from the active set, even if the first probe fails.
    for shard in shards:
        backup=archive/shard.name
        backup.mkdir(exist_ok=True)
        for path in shard.glob(f'{arch}-q*.json'):
            if is_quota(read(path)['result']):
                path.rename(backup/path.name)
        if any(backup.glob('*-q*.json')):
            for name in ('report.json',f'{arch}-predictions.jsonl'):
                if (shard/name).exists() and not (backup/name).exists():
                    (shard/name).rename(backup/name)
    for shard in shards:
        m=read(shard/'run_manifest.json')
        args=['run_dabstep','--architecture',arch,'--selection',str(ROOT/'experiments/dabstep_remaining420.json'),
              '--task-id',*m['task_ids'],'--output-dir',str(shard),'--sandbox-image',m['image_id']]
        if m['memory']:
            args+=['--memory-snapshot',str(ROOT/'memory/snapshots'/m['memory']['snapshot_id'])]
        with patch.object(sys,'argv',args),patch.object(run_dabstep,'VertexModelClient',PacedClient):
            run_dabstep.main()
    rows=assemble(condition,folder)
    with output.open('x') as out:
        for row in rows: print(json.dumps(row),file=out)
    print('Submission ready',output,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('condition',choices=['A1','A2+memory','A4+memory'])
    recover(p.parse_args().condition)
