"""Pinned DABstep scorer adapter. Labels remain evaluator-only."""
import math

from vendor.dabstep.scorer import question_scorer


def score(task_id: str, answer: str | None, label: dict, *, completed: bool) -> dict:
    if label['task_id'] != task_id:
        raise ValueError('Mismatched label')
    # An empty native answer may be valid; failed/no-answer tasks must still fail.
    correct = bool(completed and answer is not None and question_scorer(answer, label['answer']))
    diagnostic = None
    if completed and answer is not None:
        try:
            predicted, expected = float(answer.strip()), float(label['answer'].strip())
            if math.isfinite(predicted) and math.isfinite(expected):
                diagnostic = {'predicted': predicted, 'expected': expected,
                              'same_sign': (predicted >= 0) == (expected >= 0),
                              'absolute_error': abs(predicted - expected)}
        except ValueError:
            pass
    return {'task_id': task_id, 'answer': answer, 'label': label['answer'],
            'correct': correct, 'completed': completed, 'numeric_diagnostic': diagnostic}
