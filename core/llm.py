"""Person 1: implement Vertex AI with ADC; record each API attempt and usage."""
from typing import Any, Protocol
from core.schemas import ModelResponse


class ModelClient(Protocol):
    def generate(self, messages: list[dict[str, Any]], response_schema: dict[str, Any],
                 settings: dict[str, Any]) -> ModelResponse: ...
