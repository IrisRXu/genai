"""A1/A2/A3 DABstep dev runs with identical context and native scoring."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from agents.multi_agent import MultiAgent, VERSION as MULTI_VERSION, INSTRUCTIONS as MULTI_INSTRUCTIONS
from agents.baseline import BaselineAgent
from agents.react import ReactAgent
from agents.planner import PLANNER_VERSION, PLANNER_INSTRUCTIONS
from agents.memory import MemoryStore, KINDS, MEMORY_INSTRUCTIONS
from agents import dabstep_prompts, dedicated_planner, semantic_verifier
from agents.dabstep_verification import verify_evidence, validate_answer_script, POLICY_VERSION as EVIDENCE_POLICY
from core.llm import VertexModelClient
from core.sandbox import DockerSandbox
from core.schemas import TokenUsage
from evaluation.dabstep_dataset import ROOT as DATA, DABStepTask, load_tasks, prepare_context, render_task
from evaluation.dabstep_evaluator import score

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_new(path, value):
    with path.open('x', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write('\n')


def execution_recovery(result):
    had_error, recovered = False, False
    for event in result['trace']:
        if event['kind'] != 'execution':
            continue
        data = event['data']
        succeeded = data.get('exit_code') == 0 and not data.get('timed_out') and not data.get('error')
        if not succeeded:
            had_error = True
        elif had_error:
            recovered = True
    return {'had_execution_error': had_error, 'execution_recovered': recovered if had_error else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id', nargs='+', help='Default: the three preregistered hard tasks')
    parser.add_argument('--architecture', choices=('A1', 'A2', 'A3', 'A4', 'A5', 'A6', 'both', 'all'), default='A1',
                        help='A1 default; both=A1/A2, all=A1/A2/A3; A4=dedicated planner, A5=planner/coder/verifier, A6=independent execution')
    parser.add_argument('--domain-tools', action='store_true',
                        help='A6 only: retrieve and expose local fee analysis tools in the sandbox')
    parser.add_argument('--prepare-only', action='store_true', help='Verify/render shared input; no API or Docker calls')
    parser.add_argument('--output-dir', type=Path, help='Existing matching directory resumes missing attempts only')
    parser.add_argument('--memory-snapshot', type=Path, help='Frozen memory for A2 through A6; A1 remains unchanged')
    parser.add_argument('--memory-kinds', nargs='+', choices=KINDS,
                        help='Runtime category ablation; requires --memory-snapshot')
    parser.add_argument('--no-memory-prefetch', action='store_true',
                        help='Disable automatic full-record retrieval; retain optional search/fetch')
    parser.add_argument('--selection', type=Path, help='Frozen default-split task selection JSON')
    parser.add_argument('--sandbox-image', help='Override Docker image tag or ID')
    args = parser.parse_args()
    if args.domain_tools and args.architecture != 'A6':
        parser.error('--domain-tools requires --architecture A6')
    selection = json.loads((ROOT / 'experiments/dabstep_dev.json').read_text())
    split = 'dev'
    if args.selection:
        selection = json.loads(args.selection.read_text())
        split = 'default'
        if selection['split'] != split:
            parser.error('Expected a default-split selection')
        tasks = {row['task_id']: DABStepTask(**row) for row in selection['tasks']}
    else:
        tasks = load_tasks()
    ids = args.task_id or selection['task_ids']
    if len(ids) != len(set(ids)) or any(i not in tasks for i in ids):
        parser.error('Task IDs must be unique IDs from the selected split')
    architectures = (['A1', 'A2', 'A3'] if args.architecture == 'all' else
                     ['A1', 'A2'] if args.architecture == 'both' else [args.architecture])
    if (args.memory_kinds or args.no_memory_prefetch) and not args.memory_snapshot:
        parser.error('Memory options require --memory-snapshot')
    if args.memory_snapshot and architectures == ['A1']:
        parser.error('Memory requires A2 through A6; A1 is the unchanged one-shot baseline')
    config = json.loads((ROOT / 'config.json').read_text())
    files, context, manifest = prepare_context()
    if args.selection and selection['revision'] != manifest['revision']:
        parser.error('Selection and context revisions differ')
    memory = (MemoryStore(args.memory_snapshot,
                          expected_sources={Path(path).name: digest(path) for path in files},
                          allowed_kinds=args.memory_kinds,
                          auto_retrieve=not args.no_memory_prefetch) if args.memory_snapshot else None)
    memory_config = memory.configuration() if memory else None
    conditions = {a: a + ('+memory' if memory and a != 'A1' else '') for a in architectures}
    if args.domain_tools:
        conditions['A6'] += '+domain-tools'
    packets = {i: render_task(tasks[i], context) for i in ids}
    cap = len(ids) * sum(config['a1']['max_llm_calls'] if a == 'A1' else config['react']['max_llm_calls'] for a in architectures)
    if args.prepare_only:
        print(json.dumps({'task_ids': ids, 'architectures': architectures, 'model_call_cap': cap,
                          'conditions': conditions, 'memory': memory_config,
                          'evidence_policy': EVIDENCE_POLICY if any(a != 'A1' for a in architectures) else None,
                          'context_files': files, 'shared_context_characters': len(context),
                          'task_packet_sha256': {i: hashlib.sha256(p.encode()).hexdigest() for i, p in packets.items()},
                          'labels_in_input': False, 'model_calls': 0}, indent=2))
        return
    sandbox = DockerSandbox(
        allowed_root=DATA / 'context', allowed_extensions=('.csv', '.json', '.md'),
        allowed_files=files,
    )
    sandbox.image_id = subprocess.run(
        ['docker', 'image', 'inspect', args.sandbox_image or config['sandbox']['image'], '--format', '{{.Id}}'],
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout.strip()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    directory = (args.output_dir or ROOT / 'result/dabstep' / (stamp + '-' + uuid.uuid4().hex[:8])).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    order = [(i, a) for index, i in enumerate(ids)
             for a in (architectures if index % 2 == 0 else list(reversed(architectures)))]
    harness = [
        'agents/baseline.py', 'agents/react.py', 'agents/planner.py', 'agents/memory.py', 'agents/verification.py', 'agents/prompts.py', 'agents/dabstep_prompts.py',
        'core/llm.py', 'core/sandbox.py', 'core/schemas.py', 'core/dataset_metadata.py',
        'evaluation/dabstep_dataset.py', 'evaluation/dabstep_evaluator.py',
        'agents/semantic_verifier.py', 'agents/dabstep_verification.py', 'agents/dedicated_planner.py',
        'examples/run_dabstep.py', 'vendor/dabstep/scorer.py',
    ]
    if 'A6' in architectures:
        harness.extend(['agents/multi_agent.py', 'memory_assets/range_predicates.py'])
    if args.domain_tools:
        harness.append('memory_assets/fee_tools.py')
    frozen = {
        'evidence_policy': EVIDENCE_POLICY if any(a != 'A1' for a in architectures) else None,
        'react_prompt_version': dabstep_prompts.REACT_PROMPT_VERSION if set(architectures) - {'A1', 'A6'} else None,
        'memory': memory_config, 'conditions': conditions,
        'planner_policy': PLANNER_VERSION if 'A3' in architectures else None,
        'multi_agent_policy': MULTI_VERSION if 'A6' in architectures else None,
        'dedicated_planner_policy': dedicated_planner.VERSION if set(architectures) & {'A4', 'A5', 'A6'} else None,
        'semantic_review_policy': semantic_verifier.VERSION if 'A5' in architectures else None,
        'benchmark': 'DABstep', 'split': split, 'selection': selection,
        'task_ids': ids, 'architectures': architectures, 'run_order': order,
        'model_call_cap': cap, 'config': config, 'image_id': sandbox.image_id,
        'dataset_revision': manifest['revision'],
        'scorer_provenance': json.loads((ROOT / 'vendor/dabstep/provenance.json').read_text()),
        'manifest_sha256': digest(DATA / 'manifest.json'),
        'tasks_sha256': digest(args.selection or DATA / 'tasks/dev.jsonl'),
        'labels_sha256': digest(DATA / 'labels/dev.jsonl') if split == 'dev' else None,
        'context_hashes': {Path(path).name: digest(path) for path in files},
        'harness_sha256': {name: digest(ROOT / name) for name in harness},
        'system_instructions': {'A1': dabstep_prompts.BASELINE,
                                'A2': dabstep_prompts.REACT + (MEMORY_INSTRUCTIONS if memory else ''),
                                'A3': dabstep_prompts.REACT + PLANNER_INSTRUCTIONS + (MEMORY_INSTRUCTIONS if memory else ''),
                                'A4': dabstep_prompts.REACT + (MEMORY_INSTRUCTIONS if memory else '')},
        'dedicated_planner_instruction': dedicated_planner.INSTRUCTIONS if set(architectures) & {'A4', 'A5', 'A6'} else None,
        'task_packets': packets,
    }
    if 'A6' in architectures:
        frozen['system_instructions']['A6'] = MULTI_INSTRUCTIONS
    # JSON round trip normalizes the tuple run-order before resume comparison.
    frozen = json.loads(json.dumps(frozen))
    manifest_path = directory / 'run_manifest.json'
    if manifest_path.exists():
        if json.loads(manifest_path.read_text()) != frozen:
            raise ValueError('Manifest changed; existing attempts retained, refusing resume')
    else:
        save_new(manifest_path, frozen)
    print(f'Artifacts: {directory}; maximum {cap} model calls for this selection', flush=True)
    missing = [(i, a) for i, a in order if not (directory / f'{a}-q{i}.json').exists()]
    if missing:
        with VertexModelClient() as client:
            agents = {
                'A6': MultiAgent(client, sandbox, config, memory, domain_tools=args.domain_tools),
                'A1': BaselineAgent(client, sandbox, config,
                                    system_instruction=dabstep_prompts.BASELINE,
                                    answer_validator=dabstep_prompts.validate_stdout),
                'A2': ReactAgent(client, sandbox, config,
                                 memory_enabled=memory is not None, memory_store=memory,
                                 system_instruction=dabstep_prompts.REACT,
                                 final_validator=dabstep_prompts.validate_final,
                                 evidence_validator=verify_evidence, code_validator=validate_answer_script,
                                 verification_policy=EVIDENCE_POLICY,
                                 allow_empty_final=True),
                'A3': ReactAgent(client, sandbox, config, planning_enabled=True,
                                 memory_enabled=memory is not None, memory_store=memory,
                                 system_instruction=dabstep_prompts.REACT,
                                 final_validator=dabstep_prompts.validate_final,
                                 evidence_validator=verify_evidence, code_validator=validate_answer_script,
                                 verification_policy=EVIDENCE_POLICY,
                                 allow_empty_final=True),
                'A4': ReactAgent(client, sandbox, config, upfront_planning=True,
                                 memory_enabled=memory is not None, memory_store=memory,
                                 system_instruction=dabstep_prompts.REACT,
                                 final_validator=dabstep_prompts.validate_final,
                                 evidence_validator=verify_evidence, code_validator=validate_answer_script,
                                 verification_policy=EVIDENCE_POLICY,
                                 allow_empty_final=True),
                'A5': ReactAgent(client, sandbox, config, upfront_planning=True, semantic_review=True,
                                 memory_enabled=memory is not None, memory_store=memory,
                                 system_instruction=dabstep_prompts.REACT,
                                 final_validator=dabstep_prompts.validate_final,
                                 evidence_validator=verify_evidence, code_validator=validate_answer_script,
                                 verification_policy=EVIDENCE_POLICY,
                                 allow_empty_final=True),
            }
            for task_id, architecture in missing:
                result = agents[architecture].run(packets[task_id], files)
                artifact = {
                    'benchmark': 'DABstep', 'task_id': task_id, 'architecture': architecture,
                    'condition': conditions[architecture],
                    'memory': memory_config if architecture != 'A1' else None,
                    'task_packet_sha256': hashlib.sha256(packets[task_id].encode()).hexdigest(),
                    'result': result.to_dict(),
                    'prediction': {'task_id': task_id, 'agent_answer': result.answer if result.status == 'completed' else ''},
                }
                save_new(directory / f'{architecture}-q{task_id}.json', artifact)
                print(json.dumps({'task_id': task_id, 'architecture': architecture,
                                  'status': result.status, 'answer': result.answer,
                                  'llm_calls': result.llm_calls, 'execution_calls': result.execution_calls}, ensure_ascii=False), flush=True)
    if split == 'default':
        summary = {}
        for architecture in architectures:
            artifacts = [json.loads((directory / f'{architecture}-q{i}.json').read_text()) for i in ids]
            results = [artifact['result'] for artifact in artifacts]
            predictions = [artifact['prediction'] for artifact in artifacts]
            (directory / f'{architecture}-predictions.jsonl').write_text(
                ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in predictions))
            summary[architecture] = {
                'total': len(results), 'accuracy': None,
                'completed': sum(row['status'] == 'completed' for row in results),
                'by_level': {level: {
                    'total': sum(tasks[i].level == level for i in ids),
                    'completed': sum(tasks[i].level == level and row['status'] == 'completed'
                                     for i, row in zip(ids, results)),
                } for level in sorted({tasks[i].level for i in ids})},
                'model_calls': sum(row['llm_calls'] for row in results),
                'execution_calls': sum(row['execution_calls'] for row in results),
                'usage': asdict(TokenUsage.aggregate([TokenUsage(**row['usage']) for row in results])),
                'latency_seconds': sum(row['latency_seconds'] for row in results),
            }
        report = {'benchmark': 'DABstep', 'split': split, 'task_ids': ids,
                  'conditions': conditions, 'summary': summary, 'scoring': 'Labels unavailable locally'}
        (directory / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(summary, indent=2), flush=True)
        return

    # Gold answers are parsed only after all model work is saved.
    labels = {r['task_id']: r for r in map(json.loads, (DATA / 'labels/dev.jsonl').read_text().splitlines())}
    scores = []
    artifacts = [json.loads((directory / f'{a}-q{i}.json').read_text()) for i, a in order]
    for artifact in artifacts:
        result = artifact['result']
        task_id = artifact['task_id']
        scoring = score(task_id, result['answer'], labels[task_id], completed=result['status'] == 'completed')
        scoring.update({'architecture': artifact['architecture'], 'status': result['status'],
                        'llm_calls': result['llm_calls'], 'execution_calls': result['execution_calls'],
                        'latency_seconds': result['latency_seconds'], 'usage': result['usage'],
                        **execution_recovery(result)})
        scores.append(scoring)
    summary = {}
    for architecture in architectures:
        rows = [r for r in scores if r['architecture'] == architecture]
        correct = sum(r['correct'] for r in rows)
        summary[architecture] = {
            'correct': correct, 'total': len(rows), 'accuracy': correct / len(rows),
            'completed': sum(r['completed'] for r in rows),
            'model_calls': sum(r['llm_calls'] for r in rows),
            'execution_calls': sum(r['execution_calls'] for r in rows),
            'usage': asdict(TokenUsage.aggregate([TokenUsage(**r['usage']) for r in rows])),
            'latency_seconds': sum(r['latency_seconds'] for r in rows),
        }
    assert sum(r['llm_calls'] for r in scores) <= cap
    report = {'planner_policy': PLANNER_VERSION if 'A3' in architectures else None,
        'multi_agent_policy': MULTI_VERSION if 'A6' in architectures else None,
        'dedicated_planner_policy': dedicated_planner.VERSION if set(architectures) & {'A4', 'A5', 'A6'} else None,
              'memory': memory_config, 'conditions': conditions,
              'evidence_policy': EVIDENCE_POLICY if any(a != 'A1' for a in architectures) else None,
              'react_prompt_version': dabstep_prompts.REACT_PROMPT_VERSION if set(architectures) - {'A1', 'A6'} else None,
              'benchmark': 'DABstep', 'split': 'dev', 'task_ids': ids, 'summary': summary,
              'scores': scores, 'estimated_cost_usd': None,
              'scorer_caveat': 'Official scorer preserved verbatim; its numeric extraction ignores minus signs. Numeric sign/error diagnostics are separate and do not replace official scores.',
              'scope': 'Single-trial development tasks with public labels; no statistical significance claim.'}
    (directory / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    with (directory / 'summary.csv').open('w', newline='') as handle:
        fields = ['task_id', 'architecture', 'status', 'correct', 'llm_calls', 'execution_calls', 'latency_seconds', 'answer', 'label']
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row[key] for key in fields} for row in scores)
    print(json.dumps(summary, indent=2), flush=True)
    print(f'Report: {directory / "report.json"}', flush=True)


if __name__ == '__main__':
    main()
