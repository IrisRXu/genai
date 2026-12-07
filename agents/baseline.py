"""Person 1: one model request, at most one execution, no repair call."""
from typing import Any
from core.llm import ModelClient
from core.sandbox import Sandbox
from core.schemas import AgentResult


class BaselineAgent:
    def __init__(self, llm: ModelClient, sandbox: Sandbox, config: dict[str, Any]):
        self.llm, self.sandbox, self.config = llm, sandbox, config

    def run(self, question: str, files: list[str]) -> AgentResult:
        raise NotImplementedError('Implement A1 using the shared client and sandbox')
