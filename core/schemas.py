"""Shared, dependency-free contracts. Labels belong only to evaluation.

Dataclasses define Python interfaces; parse_action validates untrusted model JSON.
Durations are seconds, costs USD, and unknown usage is None (never assumed zero).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class BenchmarkQuestion:
    id: int
    question: str
    concepts: list[str]
    constraints: str
    format: str
    file_name: str
    level: str


@dataclass(frozen=True)
class TaskInput:
    """Rendered packet excludes labels; files are approved host paths.

    The renderer includes sandbox paths and identical metadata in question.
    Pass question and files to Agent.run; keep question_id with the runner.
    """
    question_id: int
    question: str
    files: list[str]


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    total_tokens: int | None = None

    @classmethod
    def aggregate(cls, usages: list[TokenUsage]) -> TokenUsage:
        """A total is unknown if any call lacks that field; no calls means zero."""
        totals = {}
        for name in cls.__dataclass_fields__:
            values = [getattr(usage, name) for usage in usages]
            totals[name] = None if any(v is None for v in values) else sum(values)
        return cls(**totals)


@dataclass(frozen=True)
class ExecuteAction:
    code: str
    action: Literal['execute'] = field(default='execute', init=False)


@dataclass(frozen=True)
class FinalAction:
    answer: str
    action: Literal['final'] = field(default='final', init=False)


Action = ExecuteAction | FinalAction


def parse_action(text: str, *, allow_empty_answer: bool = False) -> Action:
    """Strict A1/A2 action parser; errors become controller observations.

    No Markdown stripping or model-based repair. Planner fields and optional
    memory retrieval actions are handled separately by their controller strategies.
    """
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError('Action must be a JSON object') from exc
    if not isinstance(value, dict):
        raise ValueError('Action must be a JSON object')
    kind = value.get('action')
    payload = 'code' if kind == 'execute' else 'answer' if kind == 'final' else None
    if payload is None or set(value) != {'action', payload}:
        raise ValueError('Expected exactly action/code or action/answer')
    if not isinstance(value[payload], str) or (
        not value[payload].strip() and not (kind == 'final' and allow_empty_answer)
    ):
        raise ValueError(f'{payload} must be a nonempty string')
    return ExecuteAction(value[payload]) if kind == 'execute' else FinalAction(value[payload])


@dataclass(frozen=True)
class ModelResponse:
    text: str = ''
    usage: TokenUsage = field(default_factory=TokenUsage)
    duration_seconds: float = 0.0
    requested_model: str = ''
    returned_model: str | None = None
    raw_usage: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass(frozen=True)
class ExecutionResult:
    stdout: str = ''
    stderr: str = ''
    exit_code: int | None = None
    timed_out: bool = False
    duration_seconds: float = 0.0
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    error: str | None = None  # Sandbox/startup failure, distinct from Python stderr.

    @property
    def succeeded(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and self.error is None


@dataclass(frozen=True)
class TraceEvent:
    """Ordered public actions/observations, not private model reasoning."""
    step: int
    kind: Literal['model', 'execution', 'validation', 'verification', 'plan', 'memory', 'termination']
    timestamp: str  # UTC ISO-8601
    data: dict[str, Any] = field(default_factory=dict)


AgentStatus = Literal[
    'completed', 'model_error', 'invalid_action', 'execution_error',
    'timeout', 'budget_exhausted', 'invalid_answer',
]


@dataclass(frozen=True)
class AgentResult:
    status: AgentStatus
    answer: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_seconds: float = 0.0
    llm_calls: int = 0
    execution_calls: int = 0
    estimated_cost_usd: float | None = None
    trace: list[TraceEvent] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_prediction(self, question_id: int) -> dict[str, int | str]:
        """DABench export; the scoring adapter must retain empty responses."""
        return {'id': question_id, 'response': self.answer if self.status == 'completed' and self.answer else ''}


@dataclass(frozen=True)
class PlanStep:
    id: str
    task: str
    depends_on: list[str]
    status: Literal['pending', 'done', 'blocked']
    evidence: list[int]  # Model-call IDs of preceding successful executions.
    acceptance: str
    evidence_quote: str
    kind: Literal['analysis', 'deliverable']


@dataclass(frozen=True)
class PlanState:
    steps: list[PlanStep]
    revision_reason: str
