"""One real A1 attempt for a local benchmark question; never loads labels."""
import argparse
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from agents.baseline import BaselineAgent
from agents.prompts import BASELINE_ACTION_SCHEMA, BASELINE_INSTRUCTIONS, render_task
from core.dataset_metadata import csv_metadata
from core.llm import VertexModelClient
from core.sandbox import DockerSandbox
from core.schemas import AgentResult, BenchmarkQuestion, TraceEvent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--question-id', type=int, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    data = root / 'data/dabench'
    config = json.loads((root / 'config.json').read_text())
    records = [json.loads(line) for line in (data / 'da-dev-questions.jsonl').read_text().splitlines() if line.strip()]
    matches = [record for record in records if record['id'] == args.question_id]
    if len(matches) != 1:
        parser.error(f'Expected one question record for ID {args.question_id}')
    question = BenchmarkQuestion(**matches[0])
    approved_root = (data / 'da-dev-tables').resolve()
    csv_path = (approved_root / question.file_name).resolve(strict=True)
    if not csv_path.is_relative_to(approved_root) or csv_path.suffix.lower() != '.csv':
        parser.error('Question references an unapproved CSV path')
    packet = render_task(question, f'/data/{csv_path.name}', csv_metadata(csv_path))
    manifest = json.loads((data / 'manifest.json').read_text())
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex
    directory = root / 'results/baseline'
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / f'q{question.id}-{run_id}.json'
    sandbox = DockerSandbox()
    # Initialization failures are recorded without claiming a model request.
    try:
        client = VertexModelClient()
    except Exception as exc:
        result = AgentResult(status='model_error', trace=[TraceEvent(
            1, 'termination', datetime.now(timezone.utc).isoformat(),
            {'reason': f'Client initialization failed: {type(exc).__name__}: {exc}'},
        )])
    else:
        with client:
            result = BaselineAgent(client, sandbox, config).run(packet, [str(csv_path)])
    artifact = {
        'run_id': run_id, 'architecture': 'A1', 'question_id': question.id,
        'level': question.level, 'benchmark_revision': manifest['benchmark_revision'],
        'csv_sha256': hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        'image_id': sandbox.image_id, 'config': config, 'task_packet': packet,
        'system_instruction': BASELINE_INSTRUCTIONS, 'action_schema': BASELINE_ACTION_SCHEMA,
        'prediction': result.to_prediction(question.id), 'result': result.to_dict(),
    }
    # Exclusive creation preserves every attempt; repeated commands create new runs.
    with output.open('x', encoding='utf-8') as handle:
        json.dump(artifact, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print(json.dumps({
        'question_id': question.id, 'level': question.level, 'architecture': 'A1',
        'status': result.status, 'answer': result.answer,
        'llm_calls': result.llm_calls, 'execution_calls': result.execution_calls,
        'usage': artifact['result']['usage'], 'latency_seconds': result.latency_seconds,
        'termination_reason': result.trace[-1].data['reason'], 'artifact': str(output),
        'scored': False,
    }, ensure_ascii=False, indent=2))
    if result.status != 'completed':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
