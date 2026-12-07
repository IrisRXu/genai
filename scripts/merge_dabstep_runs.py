"""Merge disjoint compatible DABstep attempts without running any models."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from dataclasses import asdict
from pathlib import Path

from core.schemas import TokenUsage
from evaluation.dabstep_dataset import ROOT as DATA, load_tasks
from evaluation.dabstep_evaluator import score
from examples.run_dabstep import execution_recovery

COMPATIBILITY_KEYS = (
    'config', 'image_id', 'dataset_revision', 'scorer_provenance', 'context_hashes',
    'harness_sha256', 'system_instructions', 'manifest_sha256', 'tasks_sha256', 'labels_sha256',
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def preserve_copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if digest(source) != digest(target):
            raise ValueError(f'Refusing to overwrite different artifact: {target}')
    else:
        shutil.copyfile(source, target)


def save_derived(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def merge_runs(sources: list[Path], output: Path) -> dict:
    sources = [source.resolve() for source in sources]
    output = output.resolve()
    if output in sources or len(sources) != len(set(sources)):
        raise ValueError('Sources must be unique and different from the combined directory')
    manifests = [json.loads((source / 'run_manifest.json').read_text()) for source in sources]
    reference = manifests[0]
    for manifest in manifests:
        if manifest['benchmark'] != 'DABstep' or manifest['split'] != 'dev':
            raise ValueError('Only DABstep dev experiments can be merged')
        for key in COMPATIBILITY_KEYS:
            if manifest[key] != reference[key]:
                raise ValueError(f'Incompatible source experiments: {key}')
    if digest(DATA / 'labels/dev.jsonl') != reference['labels_sha256']:
        raise ValueError('Local evaluation labels differ from original experiments')
    if digest(DATA / 'tasks/dev.jsonl') != reference['tasks_sha256']:
        raise ValueError('Local questions differ from original experiments')
    artifacts, packets, provenance = {}, {}, []
    for index, (source, manifest) in enumerate(zip(sources, manifests), 1):
        batch = f'batch{index}'
        entries = []
        for task_id, architecture in manifest['run_order']:
            key = (task_id, architecture)
            if key in artifacts:
                raise ValueError('Duplicate task/architecture attempts; never select the best trial')
            path = source / f'{architecture}-q{task_id}.json'
            artifact = json.loads(path.read_text())
            packet = manifest['task_packets'][task_id]
            if artifact['task_id'] != task_id or artifact['architecture'] != architecture:
                raise ValueError('Artifact identity differs from manifest')
            if artifact['task_packet_sha256'] != hashlib.sha256(packet.encode()).hexdigest():
                raise ValueError('Artifact task input differs from manifest')
            if task_id in packets and packets[task_id] != packet:
                raise ValueError('Architectures received different input')
            artifacts[key] = (artifact, path, batch)
            packets[task_id] = packet
            entries.append({'task_id': task_id, 'architecture': architecture,
                            'file': path.name, 'sha256': digest(path)})
        provenance.append({'batch': batch, 'source_directory': str(source),
                           'manifest_sha256': digest(source / 'run_manifest.json'),
                           'original_task_ids': manifest['task_ids'], 'artifacts': entries})
    # All compatibility/identity checks happen before writing the combined view.
    output.mkdir(parents=True, exist_ok=True)
    for index, source in enumerate(sources, 1):
        preserve_copy(source / 'run_manifest.json', output / f'source_manifests/batch{index}.json')
        for name in ('report.json', 'failure_analysis.json', 'README.txt'):
            if (source / name).exists():
                preserve_copy(source / name, output / f'source_reports/batch{index}-{name}')
    labels = {row['task_id']: row for row in map(json.loads, (DATA / 'labels/dev.jsonl').read_text().splitlines())}
    tasks = load_tasks()
    ordered = sorted(artifacts, key=lambda key: (int(key[0]), key[1]))
    scores = []
    for task_id, architecture in ordered:
        artifact, source_path, batch = artifacts[(task_id, architecture)]
        preserve_copy(source_path, output / source_path.name)
        packet_path = output / f'inputs/q{task_id}.txt'
        packet_path.parent.mkdir(exist_ok=True)
        if packet_path.exists() and packet_path.read_text() != packets[task_id]:
            raise ValueError('Different input already saved')
        packet_path.write_text(packets[task_id])
        result = artifact['result']
        observations = []
        for event in result['trace']:
            if event['kind'] == 'model':
                text = event['data'].get('text', '')
                model_path = output / f'model_outputs/{architecture}-q{task_id}-step{event["step"]}.txt'
                model_path.parent.mkdir(exist_ok=True)
                model_path.write_text(text)
                try:
                    action = json.loads(text)
                except json.JSONDecodeError:
                    action = {}
                if isinstance(action, dict) and action.get('action') == 'execute' and isinstance(action.get('code'), str):
                    code_path = output / f'code/{architecture}-q{task_id}-step{event["step"]}.py'
                    code_path.parent.mkdir(exist_ok=True)
                    code_path.write_text(action['code'])
            elif event['kind'] == 'execution':
                observations.append(event)
        save_derived(output / f'observations/{architecture}-q{task_id}.json', observations)
        row = score(task_id, result['answer'], labels[task_id], completed=result['status'] == 'completed')
        row.update({'architecture': architecture, 'level': tasks[task_id].level,
                    'source_batch': batch, 'status': result['status'],
                    'llm_calls': result['llm_calls'], 'execution_calls': result['execution_calls'],
                    'latency_seconds': result['latency_seconds'], 'usage': result['usage'],
                    **execution_recovery(result)})
        scores.append(row)
    summary = {}
    for architecture in sorted({key[1] for key in artifacts}):
        rows = [row for row in scores if row['architecture'] == architecture]
        correct = sum(row['correct'] for row in rows)
        summary[architecture] = {
            'correct': correct, 'total': len(rows), 'accuracy': correct / len(rows),
            'completed': sum(row['completed'] for row in rows),
            'model_calls': sum(row['llm_calls'] for row in rows),
            'execution_calls': sum(row['execution_calls'] for row in rows),
            'usage': asdict(TokenUsage.aggregate([TokenUsage(**row['usage']) for row in rows])),
            'latency_seconds': sum(row['latency_seconds'] for row in rows),
            'by_level': {level: {'correct': sum(row['correct'] for row in rows if row['level'] == level),
                                 'total': sum(row['level'] == level for row in rows)}
                         for level in sorted({row['level'] for row in rows})},
        }
    report = {'benchmark': 'DABstep', 'split': 'dev', 'task_ids': sorted(packets, key=int),
              'summary': summary, 'scores': scores, 'source_batches': provenance,
              'model_calls_during_merge': 0, 'estimated_cost_usd': None,
              'scope': 'Combined first attempts; original attempts preserved byte-for-byte. Official scores and separate numeric diagnostics retained.'}
    save_derived(output / 'report.json', report)
    save_derived(output / 'combined_manifest.json', {
        'kind': 'aggregation_only_not_a_new_inference_run',
        'source_batches': provenance, 'shared_settings': {key: reference[key] for key in COMPATIBILITY_KEYS},
        'task_packets': packets, 'merge_script_sha256': digest(__file__),
    })
    with (output / 'summary.csv').open('w', newline='') as handle:
        fields = ['task_id', 'level', 'architecture', 'source_batch', 'status', 'correct',
                  'llm_calls', 'execution_calls', 'latency_seconds', 'answer', 'label']
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({field: row[field] for field in fields} for row in scores)
    (output / 'README.txt').write_text(
        'DABstep dev: combined A1 baseline results\n'
        'Original attempts are preserved byte-for-byte; no model calls during merge.\n'
        'report.json: scores, resource totals, difficulty breakdown and source provenance.\n'
        'summary.csv: one row per task and architecture.\n'
        'A1-q<ID>.json: original full attempt traces.\n'
        'inputs/: exact task packets; code/: extracted generated Python (not rerun).\n'
        'model_outputs/: original model text; observations/: execution observations.\n'
        'source_manifests/ and source_reports/: unchanged original batch records.\n'
        'combined_manifest.json: compatibility checks and provenance of this view.\n'
        'Do not pass this aggregate directory to the inference runner for resumption.\n'
        'Public dev, one attempt each; no statistical significance claim.\n'
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', type=Path, nargs='+', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    report = merge_runs(args.sources, args.output_dir)
    print(json.dumps(report['summary'], indent=2))
    print(f'Combined report: {args.output_dir / "report.json"}')


if __name__ == '__main__':
    main()
