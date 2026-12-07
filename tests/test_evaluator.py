import unittest

from evaluation.evaluator import evaluate_responses, score


class EvaluatorTests(unittest.TestCase):
    def test_upstream_numeric_tolerance_and_exact_text(self):
        label = {'id': 1, 'common_answers': [['x', '1.00'], ['kind', 'Yes']]}
        self.assertTrue(score(1, '@x[1] @kind[Yes]', label)['whole_question_correct'])
        self.assertFalse(score(1, '@x[1] @kind[yes]', label)['whole_question_correct'])
        self.assertTrue(score(1, '@x[1.0000001] @kind[Yes]', label)['whole_question_correct'])
        self.assertFalse(score(1, '@x[1.00001] @kind[Yes]', label)['whole_question_correct'])

    def test_composite_text_is_not_fuzzily_reformatted(self):
        label = {'id': 1, 'common_answers': [['x', '1, 2018, 88.32']]}
        self.assertFalse(score(1, '@x[1,2018,88.32]', label)['whole_question_correct'])

    def test_missing_empty_and_failed_predictions_count(self):
        labels = [{'id': i, 'common_answers': [['x', '1']]} for i in (1, 2, 3)]
        results = evaluate_responses(labels, [{'id': 1, 'response': '@x[1]'}, {'id': 2, 'response': ''}])
        self.assertEqual(len(results), 3)
        self.assertEqual(sum(r['whole_question_correct'] for r in results), 1)

    def test_missing_components_are_incorrect(self):
        result = score(1, '@x[1]', {'id': 1, 'common_answers': [['x', '1'], ['y', '2']]})
        self.assertEqual(result['correct_components'], 1)
        self.assertEqual(result['total_components'], 2)
        self.assertFalse(result['whole_question_correct'])

    def test_duplicate_trials_are_not_silently_selected(self):
        with self.assertRaises(ValueError):
            evaluate_responses([{'id': 1, 'common_answers': [['x', '1']]}], [
                {'id': 1, 'response': '@x[1]'}, {'id': 1, 'response': '@x[2]'},
            ])


if __name__ == '__main__':
    unittest.main()
