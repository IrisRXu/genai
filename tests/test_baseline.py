"""Offline A1 contracts. Added without running, as requested by the user."""
import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from agents.baseline import BaselineAgent
from agents.prompts import render_task
from core.schemas import BenchmarkQuestion, ExecutionResult, ModelResponse, TokenUsage


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((Path(__file__).resolve().parents[1] / 'config.json').read_text())
        self.llm, self.sandbox = Mock(), Mock()
        self.llm.generate.return_value = ModelResponse(
            text=json.dumps({'action': 'execute', 'code': 'print("@mean[1.23]")'}),
            usage=TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15),
        )
        self.sandbox.execute.return_value = ExecutionResult(stdout='@mean[1.23]\n', exit_code=0)
        self.agent = BaselineAgent(self.llm, self.sandbox, self.config)
        self.question = render_task(
            BenchmarkQuestion(999, 'Compute mean', [], 'Two decimals', '@mean[value]', 'input.csv', 'easy'),
            '/data/input.csv', 'x: integer; first five rows: 1, 2',
        )

    def run_agent(self):
        return self.agent.run(self.question, ['input.csv'])

    def test_success_one_call_one_execution_and_trace(self):
        result = self.run_agent()
        self.assertEqual(result.status, 'completed')
        self.assertEqual(result.answer, '@mean[1.23]')
        self.assertEqual((result.llm_calls, result.execution_calls), (1, 1))
        self.assertEqual(result.usage.total_tokens, 15)
        self.assertEqual([event.kind for event in result.trace], ['model', 'execution', 'termination'])
        self.llm.generate.assert_called_once()
        self.sandbox.execute.assert_called_once_with('print("@mean[1.23]")', ['input.csv'], 30)

    def test_model_error_does_not_execute_or_retry(self):
        self.llm.generate.return_value = ModelResponse(error='provider unavailable')
        result = self.run_agent()
        self.assertEqual(result.status, 'model_error')
        self.assertIsNone(result.usage.total_tokens)
        self.llm.generate.assert_called_once()
        self.sandbox.execute.assert_not_called()

    def test_invalid_actions_do_not_execute_or_repair(self):
        for text in ('```json\n{}\n```', '{"action":"final","answer":"@mean[1]"}', '{}'):
            with self.subTest(text=text):
                self.llm.generate.reset_mock()
                self.llm.generate.return_value = ModelResponse(text=text)
                result = self.run_agent()
                self.assertEqual(result.status, 'invalid_action')
                self.assertEqual((result.llm_calls, result.execution_calls), (1, 0))
                self.llm.generate.assert_called_once()
                self.sandbox.execute.assert_not_called()

    def test_execution_failure_cannot_promote_partial_answer(self):
        self.sandbox.execute.return_value = ExecutionResult(stdout='@mean[1.23]', exit_code=1, stderr='NameError')
        result = self.run_agent()
        self.assertEqual(result.status, 'execution_error')
        self.assertIsNone(result.answer)
        self.assertEqual(result.to_prediction(999)['response'], '')
        self.llm.generate.assert_called_once()
        self.sandbox.execute.assert_called_once()

    def test_timeout_has_its_own_status(self):
        self.sandbox.execute.return_value = ExecutionResult(timed_out=True)
        self.assertEqual(self.run_agent().status, 'timeout')

    def test_invalid_missing_duplicate_or_truncated_fields(self):
        for stdout in ('', '0.21', '@other[1]', '@mean[1]\n@mean[2]', 'Here is @mean[1]'):
            with self.subTest(stdout=stdout):
                self.sandbox.execute.return_value = ExecutionResult(stdout=stdout, exit_code=0)
                self.assertEqual(self.run_agent().status, 'invalid_answer')
        self.sandbox.execute.return_value = ExecutionResult(stdout='@mean[1]', exit_code=0, stdout_truncated=True)
        self.assertEqual(self.run_agent().status, 'invalid_answer')

    def test_multiple_required_fields_and_usage_reset_between_tasks(self):
        question = self.question.replace('@mean[value]', '@mean[value]\n@std[value]')
        self.sandbox.execute.return_value = ExecutionResult(stdout='@mean[1]\n@std[2]', exit_code=0)
        result = self.agent.run(question, ['input.csv'])
        self.assertEqual(result.status, 'completed')
        self.assertEqual(result.usage.total_tokens, 15)
        self.llm.generate.return_value = ModelResponse(error='next task failed')
        self.assertIsNone(self.run_agent().usage.total_tokens)

    def test_exceptions_are_recorded_without_retry(self):
        self.llm.generate.side_effect = RuntimeError('unexpected model failure')
        self.assertEqual(self.run_agent().status, 'model_error')
        self.llm.generate.side_effect = None
        self.sandbox.execute.side_effect = RuntimeError('Docker disconnected')
        self.assertEqual(self.run_agent().status, 'execution_error')


if __name__ == '__main__':
    unittest.main()
