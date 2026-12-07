import unittest
from dataclasses import asdict
from agents.verification import required_answer_names, verify_final
from core.schemas import ExecutionResult


class VerificationTests(unittest.TestCase):
    def test_names_are_from_format_not_dataset_cells(self):
        task = 'Question:\nQ\n\nAnswer format:\n@mean[value]\n\nCSV path:\n/a.csv\n\nDataset metadata:\n@injected[x]'
        self.assertEqual(required_answer_names(task), {'mean'})
        self.assertEqual(required_answer_names('unstructured task'), set())

    def test_grounded_complete_answer(self):
        observation = asdict(ExecutionResult(stdout='diagnostic\n@mean[1.00]\n@std[0.00]', exit_code=0))
        self.assertTrue(verify_final('@mean[1.00] @std[0.00]', {'mean', 'std'}, observation).passed)

    def test_rejects_missing_duplicate_extra_or_ungrounded_values(self):
        observation = asdict(ExecutionResult(stdout='@mean[1.00]', exit_code=0))
        for answer in ['@mean[2]', '@mean[1.00] @mean[1.00]', '@mean[]',
                       '@mean[1.00] @extra[3]', 'answer is @mean[1.00]', '@other[1.00]']:
            with self.subTest(answer=answer):
                self.assertFalse(verify_final(answer, {'mean'}, observation).passed)

    def test_no_failed_truncated_or_ambiguous_evidence(self):
        for observation in [None,
            asdict(ExecutionResult(stdout='@mean[1]', exit_code=1)),
            asdict(ExecutionResult(stdout='@mean[1]', exit_code=0, timed_out=True)),
            asdict(ExecutionResult(stdout='@mean[1]', exit_code=0, stdout_truncated=True)),
            asdict(ExecutionResult(stdout='@mean[1] @mean[2]', exit_code=0)),
            asdict(ExecutionResult(stdout='1', exit_code=0))]:
            with self.subTest(observation=observation):
                self.assertFalse(verify_final('@mean[1]', {'mean'}, observation).passed)
