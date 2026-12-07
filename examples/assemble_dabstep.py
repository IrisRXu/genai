"""Combine the frozen pilot and complementary expansion into one locally validated submission."""
import argparse
import hashlib
import json
from pathlib import Path
from examples.demo_results import read, ROOT, RUNS, PILOT


def assemble(condition, expansion):
    arch = condition.split('+')[0]
    expected = {r['task_id']:r for r in read(ROOT/'experiments/dabstep_full450.json')['tasks']}
    rows = {}
    pilot_dir = RUNS/PILOT[condition]
    shards = [expansion] if (expansion/'run_manifest.json').is_file() else sorted(expansion.glob('shard-*'))
    if not shards:
        raise ValueError('No expansion shards')
    for directory in (pilot_dir, *shards):
        m = read(directory/'run_manifest.json')
        if m['split'] != 'default' or m['conditions'][arch] != condition:
            raise ValueError('Wrong condition or split')
        if directory != pilot_dir:
            keys = ['config','image_id','context_hashes','dataset_revision']
            if arch != 'A1':
                keys += ['memory','evidence_policy','react_prompt_version','dedicated_planner_policy']
            if any(m[k]!=pilot[k] for k in keys) or m['system_instructions'][arch]!=pilot['system_instructions'][arch]:
                raise ValueError('Expansion settings differ from pilot')
        else:
            pilot = m
        selected = {r['task_id']:r for r in m['selection']['tasks']}
        for i in m['task_ids']:
            if selected.get(i) != expected.get(i):
                raise ValueError('Question differs from pinned full selection')
            x = read(directory/f'{arch}-q{i}.json')
            if i in rows or i not in expected or x['task_id']!=i or x['condition']!=condition:
                raise ValueError('Duplicate or incorrect task/condition')
            packet_hash = hashlib.sha256(m['task_packets'][i].encode()).hexdigest()
            if x['task_packet_sha256'] != packet_hash or x['architecture'] != arch:
                raise ValueError('Task packet or architecture mismatch')
            # Empty strings are legitimate native answers. Distinguish failed attempts.
            answer = x['result']['answer'] if x['result']['status']=='completed' else '__NO_AGENT_ANSWER__'
            if not isinstance(answer, str):
                raise ValueError('Completed prediction must be a string')
            rows[i] = {'task_id':i,'agent_answer':answer}
    if rows.keys()!=expected.keys() or len(rows)!=450:
        raise ValueError('Expected all 450 unique task IDs')
    return [rows[i] for i in expected]


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('condition',choices=PILOT)
    parser.add_argument('expansion',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    rows=assemble(args.condition,args.expansion)
    with args.output.open('x') as f:
        for row in rows:
            print(json.dumps(row),file=f)
