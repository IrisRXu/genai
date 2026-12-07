"""Score saved DABstep attempts against a complete set of reference labels."""
import argparse
import json
from pathlib import Path

from evaluation.dabstep_evaluator import score


def score_run(directory: Path, labels_path: Path) -> dict:
    manifest = json.loads((directory / 'run_manifest.json').read_text())
    labels = {}
    for line in labels_path.read_text().splitlines():
        if not line.strip():
            continue
        label = json.loads(line)
        task_id = str(label['task_id'])
        if task_id in labels or not isinstance(label['answer'], str):
            raise ValueError(f'Duplicate or invalid reference for task {task_id}')
        labels[task_id] = {**label, 'task_id': task_id}

    ids = manifest['task_ids']
    missing = set(ids) - labels.keys()
    if missing:
        raise ValueError(f'Reference labels missing for {len(missing)} of {len(ids)} tasks')
    if manifest['split'] == 'default' and all(labels[task_id]['answer'] == '' for task_id in ids):
        raise ValueError('All default-split reference answers are blank. Supply actual ground truth.')

    summary, scores = {}, []
    for architecture in manifest['architectures']:
        rows = []
        for task_id in ids:
            artifact = json.loads((directory / f'{architecture}-q{task_id}.json').read_text())
            if artifact['task_id'] != task_id or artifact['architecture'] != architecture:
                raise ValueError(f'Artifact identity mismatch for {architecture}/{task_id}')
            result = artifact['result']
            row = score(task_id, result['answer'], labels[task_id],
                        completed=result['status'] == 'completed')
            rows.append({**row, 'architecture': architecture})
        correct = sum(row['correct'] for row in rows)
        summary[architecture] = {'correct': correct, 'total': len(rows), 'accuracy': correct / len(rows)}
        scores.extend(rows)
    return {'split': manifest['split'], 'scorer': 'vendor.dabstep.scorer.question_scorer',
            'summary': summary, 'scores': scores}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_directory', type=Path)
    parser.add_argument('--labels', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        result = score_run(args.run_directory, args.labels)
    except ValueError as exc:
        parser.error(str(exc))
    if args.output:
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(result, output, indent=2)
            output.write('\n')
    print(json.dumps(result['summary'], indent=2))


if __name__ == '__main__':
    main()
