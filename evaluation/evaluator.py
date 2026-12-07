"""Person 3: adapt pinned upstream extract_format/is_equal with attribution.

Score every selected question, including missing/empty responses. Report whole-
question and component correctness. No model-based reformatting or judging.
"""
from vendor.dabench.scoring import extract_format, is_equal


def score(question_id: int, answer: str | None, label: dict) -> dict:
    """Retain missing/failed predictions; comparison semantics stay upstream."""
    if label['id'] != question_id or not label['common_answers']:
        raise ValueError('A nonempty matching label is required')
    expected = dict(label['common_answers'])
    names, values = extract_format(answer or '')
    predicted = dict(zip(names, values))
    correctness = {name: is_equal(predicted.get(name), value) for name, value in expected.items()}
    return {
        'id': question_id, 'label_answers': expected, 'predicted_answers': predicted,
        'correctness': correctness, 'whole_question_correct': all(correctness.values()),
        'correct_components': sum(correctness.values()), 'total_components': len(correctness),
    }


def evaluate_responses(labels: list[dict], responses: list[dict]) -> list[dict]:
    """One scoring record per label; duplicate predictions cannot pick the best."""
    ids = [label['id'] for label in labels]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate label IDs')
    predictions = {}
    for response in responses:
        if response['id'] in predictions:
            raise ValueError('Duplicate prediction IDs; select a trial explicitly')
        predictions[response['id']] = response.get('response')
    return [score(label['id'], predictions.get(label['id']), label) for label in labels]
