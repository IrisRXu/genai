"""Label-free DABstep dev loader and identical A1/A2 task renderer."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from core.dataset_metadata import csv_metadata

ROOT = Path(__file__).resolve().parents[1] / 'data/dabstep'


@dataclass(frozen=True)
class DABStepTask:
    task_id: str
    question: str
    guidelines: str
    level: str


def load_tasks(root: Path = ROOT) -> dict[str, DABStepTask]:
    tasks = {}
    for line in (root / 'tasks/dev.jsonl').read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if set(row) != {'task_id', 'question', 'guidelines', 'level'}:
            raise ValueError('Task records must contain question fields only, never answers')
        if row['task_id'] in tasks:
            raise ValueError('Duplicate task ID')
        tasks[row['task_id']] = DABStepTask(**row)
    return tasks


def prepare_context(root: Path = ROOT) -> tuple[list[str], str, dict]:
    manifest = json.loads((root / 'manifest.json').read_text())
    context_root = (root / 'context').resolve(strict=True)
    files, metadata, documents = [], {}, []
    for name in manifest['context_files']:
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(context_root) or not path.is_file():
            raise ValueError('Only context files may enter the task')
        expected = next(a['sha256'] for a in manifest['assets'] if a['path'] == name)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Context checksum mismatch: {path.name}')
        files.append(str(path))
        sandbox_path = '/data/' + path.name
        if path.suffix == '.md':
            documents.append(f'Document {sandbox_path}:\n{path.read_text()}')
            metadata[sandbox_path] = {'kind': 'Markdown', 'full_text_included_below': True}
        elif path.suffix == '.csv':
            metadata[sandbox_path] = json.loads(csv_metadata(path))
        elif path.suffix == '.json':
            value = json.loads(path.read_text())
            sample = value[:2] if isinstance(value, list) else dict(list(value.items())[:2])
            metadata[sandbox_path] = {'kind': type(value).__name__, 'length': len(value), 'sample': sample}
        else:
            raise ValueError('Unsupported context format')
    # This exact string is cached and reused for both architectures and every task.
    context = 'Available read-only files and metadata:\n' + json.dumps(metadata, ensure_ascii=False, indent=2)
    context += '\n\nFull business documentation:\n' + '\n\n'.join(documents)
    return files, context, manifest


def render_task(task: DABStepTask, context: str) -> str:
    return f'Question:\n{task.question}\n\nAnswer guidelines:\n{task.guidelines}\n\n{context}'
