"""Live A2 + Docker smoke test. Loads questions/CSV only, never labels."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from agents.prompts import render_task
from agents.react import ReactAgent
from core.llm import VertexModelClient
from core.sandbox import DockerSandbox
from core.schemas import BenchmarkQuestion

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--question-id', type=int, default=0)
    parser.add_argument('--prepare-only', action='store_true',
                        help='Check Docker and render input without calling Gemini')
    args = parser.parse_args()
    config_path = ROOT / 'config.json'
    config = json.loads(config_path.read_text())
    data_root = ROOT / 'data/dabench'
    records = [json.loads(line) for line in (data_root / 'da-dev-questions.jsonl').read_text().splitlines()
               if line.strip()]
    matches = [row for row in records if row['id'] == args.question_id]
    if len(matches) != 1:
        raise SystemExit(f'Expected one local question with id={args.question_id}; found {len(matches)}')
    question = BenchmarkQuestion(**matches[0])
    tables = (data_root / 'da-dev-tables').resolve()
    csv_path = (tables / question.file_name).resolve(strict=True)
    if not csv_path.is_relative_to(tables) or csv_path.suffix.lower() != '.csv':
        raise SystemExit('Question must reference a CSV inside da-dev-tables')
    sandbox = DockerSandbox(config_path)
    sandbox_path = f'/data/{csv_path.name}'
    # Deterministic setup, outside the agent budget; save separately for transparency.
    metadata_code = (
        'import json, pandas as pd\n'
        f'df = pd.read_csv({sandbox_path!r})\n'
        'print(json.dumps({"columns": list(df.columns), '
        '"dtypes": {k: str(v) for k, v in df.dtypes.items()}, '
        '"first_five_rows": json.loads(df.head(5).to_json(orient="records"))}))\n'
    )
    print('Preparing shared CSV metadata in Docker...', flush=True)
    metadata = sandbox.execute(metadata_code, [str(csv_path)], config['execution_timeout_seconds'])
    if not metadata.succeeded or metadata.stdout_truncated:
        print(json.dumps(asdict(metadata), indent=2))
        raise SystemExit('Metadata setup failed; no Gemini request made')
    packet = render_task(question, sandbox_path, json.dumps(json.loads(metadata.stdout), indent=2))
    if args.prepare_only:
        print(packet)
        return
    print(f'Running A2 for question {question.id} with {config["model"]} '
          f'(up to {config["react"]["max_llm_calls"]} paid model calls)...', flush=True)
    with VertexModelClient(config_path) as client:
        result = ReactAgent(client, sandbox, config).run(packet, [str(csv_path)])
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output = ROOT / 'results' / f'a2-smoke-q{question.id}-{stamp}-{uuid.uuid4().hex[:8]}.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({
        'question_id': question.id, 'architecture': 'A2', 'config': config,
        'image_id': sandbox.image_id, 'task_input': packet,
        'metadata_setup': asdict(metadata), 'result': result.to_dict(),
        'prediction': result.to_prediction(question.id),
    }, indent=2) + '\n')
    for event in result.trace:
        if event.kind == 'model':
            print(f'Call {event.step}: {event.data["text"]}')
        elif event.kind == 'execution':
            print(f'Observation: {json.dumps(event.data)}')
        elif event.kind == 'validation':
            print(f'Validation: {event.data["error"]}')
    print(json.dumps({
        'status': result.status, 'answer': result.answer,
        'usage': asdict(result.usage), 'llm_calls': result.llm_calls,
        'execution_calls': result.execution_calls, 'latency_seconds': result.latency_seconds,
        'saved_result': str(output),
    }, indent=2))
    if result.status != 'completed':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
