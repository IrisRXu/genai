"""Person 1: implement isolated Docker execution; never run on the host."""
from typing import Protocol
from core.schemas import ExecutionResult


class Sandbox(Protocol):
    def execute(self, code: str, task_files: list[str],
                timeout_seconds: float) -> ExecutionResult: ...
