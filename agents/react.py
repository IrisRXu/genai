"""Person 2: one bounded controller for A2 and A3; memory adds to history."""
from typing import Any
from core.llm import ModelClient
from core.sandbox import Sandbox
from core.schemas import AgentResult


class ReactAgent:
    def __init__(self, llm: ModelClient, sandbox: Sandbox, config: dict[str, Any],
                 *, memory_enabled: bool = False):
        self.llm, self.sandbox, self.config = llm, sandbox, config
        self.memory_enabled = memory_enabled

    def run(self, question: str, files: list[str]) -> AgentResult:
        raise NotImplementedError('Implement shared A2/A3 loop and per-task reset')
