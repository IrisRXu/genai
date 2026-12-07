"""Person 1: one model request, at most one execution, no repair call."""
import math
import re
from dataclasses import asdict
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Callable

from agents.prompts import BASELINE_ACTION_SCHEMA, BASELINE_INSTRUCTIONS
from core.llm import ModelClient
from core.sandbox import Sandbox
from core.schemas import AgentResult, ExecuteAction, TokenUsage, TraceEvent, parse_action

ANSWER_PATTERN = re.compile(r'@([A-Za-z_][A-Za-z0-9_]*)\[([^\[\]\r\n]+)\]')


def _validate_stdout(stdout: str, question: str) -> str | None:
    """Syntax/completeness only, never compare to labels or judge correctness."""
    matches = list(ANSWER_PATTERN.finditer(stdout))
    if not matches or ANSWER_PATTERN.sub('', stdout).strip(' \t\r\n,.'):
        return 'stdout must contain only @answer_name[value] fields'
    names = [match[1] for match in matches]
    if len(names) != len(set(names)) or any(not match[2].strip() for match in matches):
        return 'Answer fields must be unique and nonempty'
    # The common render_task packet exposes requirements independently of labels.
    marker = 'Answer format:\n'
    if marker in question:
        answer_format = question.split(marker, 1)[1].split('\n\nCSV path:', 1)[0]
        required = set(re.findall(r'@([A-Za-z_][A-Za-z0-9_]*)\[', answer_format))
        if required and set(names) != required:
            return f'Expected answer fields {sorted(required)}; received {sorted(names)}'
    return None


class BaselineAgent:
    def __init__(self, llm: ModelClient, sandbox: Sandbox, config: dict[str, Any], *,
                 system_instruction: str = BASELINE_INSTRUCTIONS,
                 answer_validator: Callable[[str, str], str | None] = _validate_stdout):
        self.llm, self.sandbox, self.config = llm, sandbox, config
        self.system_instruction = system_instruction
        self.answer_validator = answer_validator
        if config['a1'] != {'max_llm_calls': 1, 'max_execution_calls': 1}:
            raise ValueError('A1 requires one model call and at most one execution')
        timeout = config['execution_timeout_seconds']
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError('execution_timeout_seconds must be positive and finite')

    def run(self, question: str, files: list[str]) -> AgentResult:
        started = perf_counter()
        trace = []
        usage = TokenUsage()
        llm_calls, execution_calls = 0, 0

        def event(kind, data):
            trace.append(TraceEvent(
                step=len(trace) + 1, kind=kind,
                timestamp=datetime.now(timezone.utc).isoformat(), data=data,
            ))

        def finish(status, reason, answer=None):
            event('termination', {'status': status, 'reason': reason})
            return AgentResult(
                status=status, answer=answer, usage=usage,
                latency_seconds=perf_counter() - started,
                llm_calls=llm_calls, execution_calls=execution_calls, trace=trace,
            )

        llm_calls = 1
        try:
            response = self.llm.generate(
                messages=[
                    {'role': 'system', 'content': self.system_instruction},
                    {'role': 'user', 'content': question},
                ],
                response_schema=BASELINE_ACTION_SCHEMA,
                settings=self.config['generation_settings'],
            )
        except Exception as exc:
            event('model', {'error': f'{type(exc).__name__}: {exc}'})
            return finish('model_error', 'Shared model client raised an exception')
        usage = response.usage
        event('model', asdict(response))
        if response.error is not None:
            return finish('model_error', response.error)
        try:
            action = parse_action(response.text)
            if not isinstance(action, ExecuteAction):
                raise ValueError('A1 accepts only an execute action')
        except ValueError as exc:
            event('validation', {'error': str(exc)})
            return finish('invalid_action', str(exc))

        execution_calls = 1
        try:
            execution = self.sandbox.execute(
                action.code, files, self.config['execution_timeout_seconds'],
            )
        except Exception as exc:
            event('execution', {'error': f'{type(exc).__name__}: {exc}'})
            return finish('execution_error', 'Shared sandbox raised an exception')
        event('execution', asdict(execution))
        if execution.timed_out:
            return finish('timeout', 'Python execution timed out')
        if not execution.succeeded:
            return finish('execution_error', execution.error or f'Python exit code {execution.exit_code}')
        if execution.stdout_truncated:
            return finish('invalid_answer', 'stdout was truncated; answer may be incomplete')
        problem = self.answer_validator(execution.stdout, question)
        if problem is not None:
            event('validation', {'error': problem})
            return finish('invalid_answer', problem)
        return finish('completed', 'One-shot execution produced formatted answers', execution.stdout.strip())
