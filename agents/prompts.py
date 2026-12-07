"""Shared task rendering; architecture instructions will be added separately."""
from core.schemas import BenchmarkQuestion


def render_task(question: BenchmarkQuestion, sandbox_path: str, metadata: str) -> str:
    """metadata must be prepared once from the CSV, identically for all agents."""
    return '\n\n'.join([
        f'Question:\n{question.question}', f'Constraints:\n{question.constraints}',
        f'Answer format:\n{question.format}', f'CSV path:\n{sandbox_path}',
        f'Dataset metadata:\n{metadata}',
    ])
