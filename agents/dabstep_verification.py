"""Executed native-answer envelope, independent of labels or analytical truth."""
import ast
import json

from agents.verification import VerificationResult

POLICY_VERSION = 'dabstep-evidence-v3'
RESULT_PREFIX = 'DABSTEP_RESULT: '


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate result fields')
        result[key] = value
    return result



def _static_output(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _static_output(node.left), _static_output(node.right)
        if left is not None and right is not None:
            return left + right
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == 'json'
            and node.func.attr == 'dumps' and len(node.args) == 1 and not node.keywords):
        try:
            return json.dumps(ast.literal_eval(node.args[0]))
        except (ValueError, TypeError):
            return None
    return None


def validate_answer_script(code: str) -> str | None:
    """Reject direct, unconditional literal results before execution."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None  # Keep normal sandbox syntax-error feedback.
    for statement in tree.body:
        if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
            continue
        call = statement.value
        if not isinstance(call.func, ast.Name) or call.func.id != 'print' or not call.args:
            continue
        output = _static_output(call.args[0])
        if output is not None and output.startswith(RESULT_PREFIX) and output != RESULT_PREFIX:
            return ('The script prints a hardcoded DABSTEP_RESULT. Compute the answer from the '
                    'supplied data and print the formatted result. For a diagnostic-only script, '
                    'omit the result marker. Use a fallback only when a data-derived condition warrants it.')
    return None

def verify_evidence(answer: str, observation: dict | None) -> VerificationResult:
    if (observation is None or observation.get('exit_code') != 0
            or observation.get('timed_out') or observation.get('error')):
        return VerificationResult(False, ['The latest execution must succeed before final.'])
    if observation.get('stdout_truncated'):
        return VerificationResult(False, ['Result stdout was truncated; rerun with concise output.'])
    # A marked empty string is valid; empty stdout or a successful diagnostic is not.
    marker = RESULT_PREFIX.strip()
    candidates = [line.strip() for line in observation.get('stdout', '').splitlines()
                  if line.lstrip().startswith(marker)]
    if len(candidates) != 1:
        return VerificationResult(False, ['Print exactly one DABSTEP_RESULT: {"answer": "<native answer>"} '
                                          'line to stdout. Other diagnostic lines are allowed.'])
    try:
        result = json.loads(candidates[0][len(marker):], object_pairs_hook=_unique_object)
    except (ValueError, TypeError):
        return VerificationResult(False, ['Executed result must contain valid, unambiguous JSON.'])
    if not isinstance(result, dict) or set(result) != {'answer'} or not isinstance(result['answer'], str):
        return VerificationResult(False, ['Executed result must contain exactly one string field: answer.'])
    if result['answer'] != answer:
        return VerificationResult(False, ['Final answer must exactly match the latest executed result string; '
                                          'rerun code to change the answer.'])
    return VerificationResult(True, [])
