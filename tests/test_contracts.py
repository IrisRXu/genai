import json
import unittest
from agents.prompts import render_task
from core.schemas import (
    AgentResult, BenchmarkQuestion, ExecuteAction, ExecutionResult,
    FinalAction, TokenUsage, TraceEvent, parse_action,
)


class ContractTests(unittest.TestCase):
    def test_actions(self):
        self.assertEqual(parse_action('{"action":"execute","code":"print(1)"}'),
                         ExecuteAction('print(1)'))
        self.assertEqual(parse_action('{"action":"final","answer":"@mean[1]"}'),
                         FinalAction('@mean[1]'))

    def test_malformed_actions_are_not_repaired(self):
        for text in ['[]', 'null', '```json\n{}\n```', '{}',
                     '{"action":"execute","code":""}',
                     '{"action":"execute","code":42}',
                     '{"action":"final","answer":"x","code":"print(1)"}']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_action(text)

    def test_unknown_usage_is_not_zero_or_partial_total(self):
        usage = TokenUsage.aggregate([
            TokenUsage(input_tokens=10, output_tokens=4, total_tokens=14),
            TokenUsage(input_tokens=20, total_tokens=25),
        ])
        self.assertEqual(usage.input_tokens, 30)
        self.assertEqual(usage.total_tokens, 39)
        self.assertIsNone(usage.output_tokens)
        self.assertIsNone(usage.thinking_tokens)
        self.assertEqual(TokenUsage.aggregate([]).total_tokens, 0)

    def test_execution_failures(self):
        self.assertTrue(ExecutionResult(exit_code=0).succeeded)
        self.assertFalse(ExecutionResult(exit_code=0, timed_out=True).succeeded)
        self.assertFalse(ExecutionResult(exit_code=1, stderr='NameError').succeeded)
        self.assertFalse(ExecutionResult(error='Docker unavailable').succeeded)

    def test_results_are_serializable_and_failures_export_empty(self):
        result = AgentResult(status='completed', answer='@mean[1]',
                             trace=[TraceEvent(1, 'termination', '2026-12-07T00:00:00Z')])
        self.assertEqual(result.to_prediction(2), {'id': 2, 'response': '@mean[1]'})
        self.assertIsNone(json.loads(json.dumps(result.to_dict()))['usage']['input_tokens'])
        self.assertEqual(AgentResult(status='execution_error', answer='partial')
                         .to_prediction(2), {'id': 2, 'response': ''})

    def test_common_prompt_preserves_constraints_and_omits_selection_metadata(self):
        question = BenchmarkQuestion(1, 'Find mean', ['selection-only concept'],
                                     'Round to two places', '@mean[value]', 'a.csv', 'easy')
        packet = render_task(question, '/data/a.csv', 'x: int64; first rows: 1, 2')
        for text in [question.question, question.constraints, question.format, '/data/a.csv']:
            self.assertIn(text, packet)
        self.assertNotIn('selection-only concept', packet)


if __name__ == '__main__':
    unittest.main()
