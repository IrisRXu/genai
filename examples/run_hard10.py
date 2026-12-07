"""Fixed one-trial A1, A2 or A3 batch. Resume only missing records; labels loaded last."""
import argparse
import csv
import hashlib
import json
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from agents.baseline import BaselineAgent
from agents.react import ReactAgent, action_schema
from agents.verification import POLICY_VERSION
from agents.planner import Planner, PLANNER_VERSION, PLANNER_INSTRUCTIONS
from agents.prompts import BASELINE_ACTION_SCHEMA, BASELINE_INSTRUCTIONS, REACT_INSTRUCTIONS, render_task
from core.dataset_metadata import csv_metadata
from core.llm import VertexModelClient
from core.sandbox import DockerSandbox
from core.schemas import BenchmarkQuestion, TokenUsage
from evaluation.evaluator import evaluate_responses

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_new(path, value):
    with path.open('x', encoding='utf-8') as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
        handle.write('\n')


def inspect_sandbox_image(image):
    """Fail before inference with Docker's actual diagnostic and recovery hint."""
    try:
        return subprocess.run(
            ['docker', 'image', 'inspect', image, '--format', '{{.Id}}'],
            check=True, capture_output=True, text=True, timeout=30,
        ).stdout.strip()
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()
        if 'no such image' in detail.lower():
            hint = f'Build the image from the repository root: docker build -t {image} .'
        else:
            hint = 'Check Docker Desktop is running and docker context show selects the intended engine.'
        raise SystemExit(f'Docker preflight failed: {detail}\n{hint}\nNo model calls were made.') from None
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f'Docker preflight failed: {exc}\nCheck Docker installation and Desktop status. '
                         'No model calls were made.') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--architecture', choices=['A1', 'A2', 'A3'], default='A1')
    parser.add_argument('--selection', type=Path, default=ROOT / 'experiments/hard10.json',
                        help='Frozen ten-question selection manifest')
    parser.add_argument('--output-dir', type=Path, help='Reuse the same directory to resume missing runs only')
    args = parser.parse_args()
    selection = json.loads(args.selection.read_text())
    ids = selection['selected_ids']
    if len(ids) != 10 or len(set(ids)) != 10 or selection['run_cap'] != 10:
        raise ValueError('Expected exactly ten unique, preselected IDs and run cap 10')
    config = json.loads((ROOT / 'config.json').read_text())
    architecture = args.architecture
    agent_type = BaselineAgent if architecture == 'A1' else ReactAgent
    budgets = config['a1' if architecture == 'A1' else 'react']
    # Reuse the frozen question selection, but record this architecture's budgets.
    selection = {**selection, 'architecture': architecture,
                 'max_llm_calls_per_question': budgets['max_llm_calls'],
                 'max_execution_calls_per_question': budgets['max_execution_calls']}
    data = ROOT / 'data/dabench'
    records = [json.loads(line) for line in (data / 'da-dev-questions.jsonl').read_text().splitlines() if line.strip()]
    questions = {q['id']: BenchmarkQuestion(**q) for q in records}
    tasks = {}
    approved = (data / 'da-dev-tables').resolve()
    for question_id in ids:
        question = questions[question_id]
        if question.level != 'hard':
            raise ValueError(f'Question {question_id} is not hard')
        path = (approved / question.file_name).resolve(strict=True)
        if not path.is_relative_to(approved) or path.suffix.lower() != '.csv':
            raise ValueError('Unapproved CSV path')
        tasks[question_id] = {
            'files': [str(path)], 'csv_sha256': digest(path),
            'packet': render_task(question, f'/data/{path.name}', csv_metadata(path)),
        }
    sandbox = DockerSandbox()
    # Fail before paid inference if the exact local sandbox image is unavailable.
    sandbox.image_id = inspect_sandbox_image(config['sandbox']['image'])
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    directory = (args.output_dir or ROOT / 'results/hard10' / architecture.lower() / (stamp + '-' + uuid.uuid4().hex)).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    harness_files = [
        ('agents/baseline.py' if architecture == 'A1' else 'agents/react.py'), 'agents/prompts.py', 'core/llm.py', 'core/sandbox.py',
        'core/schemas.py', 'core/dataset_metadata.py', 'examples/run_hard10.py',
        'evaluation/evaluator.py', 'vendor/dabench/scoring.py',
    ]
    if architecture != 'A1':
        harness_files.extend(['agents/verification.py', 'agents/planner.py'])
    frozen = {
        'verification_policy': POLICY_VERSION if architecture != 'A1' else None,
        'architecture': architecture, 'selection': selection, 'config': config, 'image_id': sandbox.image_id,
        'system_instruction': BASELINE_INSTRUCTIONS if architecture == 'A1' else REACT_INSTRUCTIONS + (PLANNER_INSTRUCTIONS if architecture == 'A3' else ''),
        'planner_policy': PLANNER_VERSION if architecture == 'A3' else None,
        'action_schema': BASELINE_ACTION_SCHEMA if architecture == 'A1' else {
            'execute_only': action_schema(execute=True, final=False),
            'execute_or_final': action_schema(execute=True, final=True),
            'final_only': action_schema(execute=False, final=True),
        },
        'questions_sha256': digest(data / 'da-dev-questions.jsonl'),
        'labels_sha256': digest(data / 'da-dev-labels.jsonl'),
        'harness_sha256': {name: digest(ROOT / name) for name in harness_files},
        'tasks': {str(i): tasks[i] for i in ids},
    }
    if architecture == 'A3':
        frozen['action_schema'] = {name: Planner().schema(schema)
                                   for name, schema in frozen['action_schema'].items()}
    manifest_path = directory / 'run_manifest.json'
    if manifest_path.exists():
        if json.loads(manifest_path.read_text()) != frozen:
            raise ValueError('Manifest changed; cannot resume this experiment')
    else:
        save_new(manifest_path, frozen)
    print(f'{architecture} batch artifacts: {directory}', flush=True)
    print(f'At most {len(ids) * budgets["max_llm_calls"]} model calls and '
          f'{len(ids) * budgets["max_execution_calls"]} executions for a new batch.', flush=True)
    missing = [i for i in ids if not (directory / f'q{i}.json').exists()]
    if missing:
        with VertexModelClient() as client:
            agent = (agent_type(client, sandbox, config, planning_enabled=True)
                     if architecture == 'A3' else agent_type(client, sandbox, config))
            for question_id in missing:
                task = tasks[question_id]
                result = agent.run(task['packet'], task['files'])
                artifact = {
                    'question_id': question_id, 'architecture': architecture,
                    'prediction': result.to_prediction(question_id),
                    'result': result.to_dict(), 'image_id': sandbox.image_id,
                }
                save_new(directory / f'q{question_id}.json', artifact)
                print(json.dumps({
                    'question_id': question_id, 'status': result.status,
                    'answer': result.answer, 'latency_seconds': result.latency_seconds,
                }, ensure_ascii=False), flush=True)

    # Only evaluation sees labels, after every model/execution attempt is saved.
    labels = {q['id']: q for q in map(json.loads, (data / 'da-dev-labels.jsonl').read_text().splitlines())}
    artifacts = [json.loads((directory / f'q{i}.json').read_text()) for i in ids]
    if any(a['architecture'] != architecture for a in artifacts):
        raise ValueError('Run artifacts contain a different architecture')
    scores = evaluate_responses([labels[i] for i in ids], [a['prediction'] for a in artifacts])
    totals = TokenUsage.aggregate([TokenUsage(**a['result']['usage']) for a in artifacts])
    for artifact, scoring in zip(artifacts, scores):
        scoring['status'] = artifact['result']['status']
        scoring['artifact'] = str(directory / f'q{scoring["id"]}.json')
    correct = sum(s['whole_question_correct'] for s in scores)
    report = {
        'verification_policy': POLICY_VERSION if architecture != 'A1' else None,
        'architecture': architecture, 'selected_ids': ids, 'correct_questions': correct, 'total_questions': len(ids),
        'accuracy': correct / len(ids),
        'incorrect_ids': [s['id'] for s in scores if not s['whole_question_correct']],
        'completed_questions': sum(a['result']['status'] == 'completed' for a in artifacts),
        'total_llm_calls': sum(a['result']['llm_calls'] for a in artifacts),
        'total_execution_calls': sum(a['result']['execution_calls'] for a in artifacts),
        'usage': totals.__dict__, 'estimated_model_cost_usd': None,
        'total_agent_latency_seconds': sum(a['result']['latency_seconds'] for a in artifacts),
        'scores': scores,
    }
    # Derived reports may be regenerated; original manifests/attempts never overwritten.
    (directory / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    with (directory / 'summary.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            'id', 'status', 'whole_question_correct', 'correct_components',
            'total_components', 'latency_seconds', 'total_tokens',
        ])
        writer.writeheader()
        for scoring, artifact in zip(scores, artifacts):
            writer.writerow({
                **{key: scoring[key] for key in ('id', 'status', 'whole_question_correct', 'correct_components', 'total_components')},
                'latency_seconds': artifact['result']['latency_seconds'],
                'total_tokens': artifact['result']['usage']['total_tokens'],
            })
    print(json.dumps({key: value for key, value in report.items() if key != 'scores'}, indent=2), flush=True)
    print(f'Report: {directory / "report.json"}', flush=True)


if __name__ == '__main__':
    main()
