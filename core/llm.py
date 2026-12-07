"""Shared Vertex AI client: one request per generate(), with external ADC."""
from __future__ import annotations

import json
import math
from pathlib import Path
from time import perf_counter
from typing import Any, Protocol

from core.schemas import ModelResponse, TokenUsage

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / 'config.json'
GENERATION_KEYS = {
    'temperature', 'top_p', 'top_k', 'max_output_tokens', 'stop_sequences',
    'seed', 'thinking_config',
}


class ModelClient(Protocol):
    def generate(self, messages: list[dict[str, Any]],
                 response_schema: dict[str, Any] | None = None,
                 settings: dict[str, Any] | None = None) -> ModelResponse: ...


class VertexModelClient:
    """Use the shared config and return the existing ModelResponse contract.

    Messages use {'role': 'user'|'assistant'|'model'|'system', 'content': str}.
    System messages must precede conversation messages. Observations are user
    messages; this client never executes tools, repairs output, or retries.
    SDK imports are lazy so starter contracts still work without dependencies.
    """

    def __init__(self, config_path: str | Path = DEFAULT_CONFIG):
        from google import genai
        from google.genai import types

        config = json.loads(Path(config_path).read_text(encoding='utf-8'))
        for key in ('project', 'location', 'model'):
            if not isinstance(config.get(key), str) or not config[key].strip():
                raise ValueError(f'{key} must be a nonempty string')
        timeout = config['request_timeout_seconds']
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError('request_timeout_seconds must be a positive finite number')
        if config['retry_policy'] != {'max_attempts': 1}:
            raise ValueError('Only retry_policy={"max_attempts": 1} is supported')
        self.generation_settings = dict(config['generation_settings'] or {})
        self._validate_settings(self.generation_settings)
        self.model = config['model']
        self._types = types
        self._client = genai.Client(
            vertexai=True,
            project=config['project'],
            location=config['location'],
            http_options=types.HttpOptions(
                timeout=math.ceil(timeout * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    @staticmethod
    def _validate_settings(settings: dict[str, Any]) -> None:
        unsupported = set(settings) - GENERATION_KEYS
        if unsupported:
            raise ValueError(f'Unsupported generation settings: {sorted(unsupported)}')

    def _prepare_messages(self, messages):
        if not isinstance(messages, list) or not messages:
            raise ValueError('messages must be a nonempty list')
        contents, system = [], []
        for message in messages:
            if not isinstance(message, dict) or set(message) != {'role', 'content'}:
                raise ValueError('Each message must contain exactly role and content')
            role, text = message['role'], message['content']
            if not isinstance(text, str) or not text.strip():
                raise ValueError('Message content must be a nonempty string')
            if role == 'system':
                if contents:
                    raise ValueError('System messages must come first')
                system.append(text)
            elif role in ('user', 'assistant', 'model'):
                contents.append(self._types.Content(
                    role='model' if role == 'assistant' else role,
                    parts=[self._types.Part.from_text(text=text)],
                ))
            else:
                raise ValueError(f'Unsupported message role: {role!r}')
        if not contents:
            raise ValueError('At least one conversation message is required')
        return contents, '\n\n'.join(system) if system else None

    def generate(self, messages: list[dict[str, Any]],
                 response_schema: dict[str, Any] | None = None,
                 settings: dict[str, Any] | None = None) -> ModelResponse:
        # Invalid local configuration raises before any model request is made.
        contents, system = self._prepare_messages(messages)
        generation = dict(self.generation_settings)
        generation.update(settings or {})
        self._validate_settings(generation)
        request_config = self._types.GenerateContentConfig(
            **generation,
            system_instruction=system,
            candidate_count=1,
            response_mime_type='application/json' if response_schema is not None else None,
            response_json_schema=response_schema,
            automatic_function_calling=self._types.AutomaticFunctionCallingConfig(disable=True),
            # SDK 3.x otherwise follows CONTINUATION with additional paid calls.
            automatic_continuation=False,
        )
        started = perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=contents, config=request_config,
            )
        except Exception as exc:
            return ModelResponse(
                requested_model=self.model,
                duration_seconds=perf_counter() - started,
                error=f'{type(exc).__name__}: {exc}',
            )

        duration = perf_counter() - started
        metadata = response.usage_metadata
        usage = TokenUsage(
            input_tokens=metadata.prompt_token_count,
            output_tokens=metadata.candidates_token_count,
            thinking_tokens=metadata.thoughts_token_count,
            total_tokens=metadata.total_token_count,
        ) if metadata is not None else TokenUsage()
        # Read only public text from the single candidate, never thought parts.
        candidate = (response.candidates or [None])[0]
        content = candidate.content if candidate is not None else None
        text = ''.join(
            part.text for part in (content.parts or [])
            if part.text is not None and not part.thought
        ) if content is not None else ''
        error = None
        if not text.strip():
            finish = candidate.finish_reason if candidate is not None else None
            feedback = response.prompt_feedback
            block = feedback.block_reason if feedback is not None else None
            error = f'EmptyModelResponse: finish_reason={finish}; block_reason={block}'
        return ModelResponse(
            text=text,
            usage=usage,
            duration_seconds=duration,
            requested_model=self.model,
            returned_model=response.model_version,
            raw_usage=metadata.model_dump(mode='json') if metadata is not None else {},
            error=error,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> VertexModelClient:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
