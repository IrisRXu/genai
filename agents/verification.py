"""Label-free DABench answer/evidence checks; not an analytical correctness judge."""
from __future__ import annotations

import re
from dataclasses import dataclass

PATTERN = re.compile(r'@(\w+)\[([^\]\n]*)\]')
POLICY_VERSION = 'react-verification-v1'


def required_answer_names(task: str) -> set[str]:
    """Read only the shared renderer's answer-format section, never labels."""
    if 'Answer format:\n' not in task:
        return set()
    section = task.split('Answer format:\n', 1)[1].split('\n\nCSV path:', 1)[0]
    return {name for name, _ in PATTERN.findall(section)}


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    errors: list[str]


def verify_final(answer: str, required: set[str], observation: dict | None) -> VerificationResult:
    errors = []
    matches = PATTERN.findall(answer)
    names = [name for name, _ in matches]
    if not matches or any(not value.strip() for _, value in matches):
        errors.append('Provide nonempty @answer_name[value] components.')
    if len(names) != len(set(names)):
        errors.append('Duplicate final answer names are not allowed.')
    if PATTERN.sub('', answer).strip():
        errors.append('Final must contain only answer components separated by whitespace.')
    if required and set(names) != required:
        errors.append(f'Expected exactly these answer names: {sorted(required)}.')
    if observation is None or observation.get('exit_code') != 0 or observation.get('timed_out') or observation.get('error'):
        errors.append('The most recent execution must succeed before submitting final.')
    elif observation.get('stdout_truncated'):
        errors.append('Evidence stdout was truncated; execute again with concise answer output.')
    else:
        evidence = {}
        for name, value in PATTERN.findall(observation['stdout']):
            evidence.setdefault(name, []).append(value.strip())
        for name, value in matches:
            if evidence.get(name) != [value.strip()]:
                errors.append(f'{name} must exactly match a unique answer component printed by the latest successful execution.')
    return VerificationResult(not errors, errors)
