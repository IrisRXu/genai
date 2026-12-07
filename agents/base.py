"""Interface for the runner and all three architectures."""
from typing import Protocol
from core.schemas import AgentResult


class Agent(Protocol):
    def run(self, question: str, files: list[str]) -> AgentResult: ...
