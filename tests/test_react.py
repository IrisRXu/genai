import json
import unittest
from copy import deepcopy

from agents.react import ReactAgent
from core.schemas import ExecutionResult, ModelResponse, TokenUsage


def execute(code='print(1)'):
    return json.dumps({'action': 'execute', 'code': code})


def final(answer='@mean[1]'):
    return json.dumps({'action': 'final', 'answer': answer})


class FakeModel:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def generate(self, messages, response_schema=None, settings=None):
        self.requests.append(deepcopy((messages, response_schema, settings)))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response if isinstance(response, ModelResponse) else ModelResponse(
            text=response, usage=TokenUsage(10, 5, 0, 15))


class FakeSandbox:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def execute(self, code, task_files, timeout_seconds):
        self.requests.append((code, task_files, timeout_seconds))
        result = next(self.responses)
        if isinstance(result, Exception):
            raise result
        return result


class ReactTests(unittest.TestCase):
    def agent(self, responses, observations=(), calls=6, executions=5):
        model, sandbox = FakeModel(responses), FakeSandbox(observations)
        agent = ReactAgent(model, sandbox, {
            'react': {'max_llm_calls': calls, 'max_execution_calls': executions},
            'execution_timeout_seconds': 30, 'generation_settings': {},
            'sandbox': {'output_limit_chars': 100},
        })
        return agent, model, sandbox

    def test_recovery_history_and_accounting(self):
        agent, model, sandbox = self.agent([execute('bad'), execute('fixed'), final()], [
            ExecutionResult(stderr='NameError', exit_code=1),
            ExecutionResult(stdout='@mean[1]', exit_code=0),
        ])
        result = agent.run('Task A', ['a.csv'])
        self.assertEqual((result.status, result.llm_calls, result.execution_calls), ('completed', 3, 2))
        self.assertEqual(result.usage.total_tokens, 45)
        self.assertIn('NameError', str(model.requests[1][0]))
        self.assertEqual(sandbox.requests[1], ('fixed', ['a.csv'], 30))
        self.assertGreaterEqual(result.latency_seconds, 0)
        self.assertEqual(result.trace[-1].kind, 'termination')
        json.dumps(result.to_dict())

    def test_invalid_and_premature_final_consume_calls(self):
        agent, _, sandbox = self.agent(['bad JSON', final(), execute(), final()], [ExecutionResult(stdout='@mean[1]', exit_code=0)])
        result = agent.run('task', [])
        self.assertEqual(result.status, 'completed')
        self.assertEqual(result.llm_calls, 4)
        self.assertEqual(len(sandbox.requests), 1)

    def test_last_turn_final_only_and_no_stdout_fallback(self):
        agent, model, sandbox = self.agent([execute(), execute()], [ExecutionResult(stdout='@mean[1]', exit_code=0)], calls=2)
        result = agent.run('task', [])
        self.assertEqual(result.status, 'budget_exhausted')
        self.assertIsNone(result.answer)
        self.assertEqual(len(sandbox.requests), 1)
        self.assertEqual(model.requests[-1][1]['properties']['action']['enum'], ['final'])

    def test_execution_limit_allows_final(self):
        agent, _, sandbox = self.agent([execute(), execute(), final()], [ExecutionResult(stdout='@mean[1]', exit_code=0)], executions=1)
        self.assertEqual(agent.run('task', []).status, 'completed')
        self.assertEqual(len(sandbox.requests), 1)

    def test_bad_final_can_be_corrected(self):
        agent, _, _ = self.agent([execute(), final('one'), final()], [ExecutionResult(stdout='@mean[1]', exit_code=0)])
        self.assertEqual(agent.run('task', []).status, 'completed')

    def test_terminal_invalid_responses(self):
        for response, status in [('bad', 'invalid_action'), (final('one'), 'invalid_answer')]:
            with self.subTest(status=status):
                agent, _, _ = self.agent([execute(), response], [ExecutionResult(stdout='@mean[1]', exit_code=0)], calls=2)
                self.assertEqual(agent.run('task', []).status, status)

    def test_model_failure_preserves_unknown_usage(self):
        for failure in [ModelResponse(error='quota'), RuntimeError('network')]:
            agent, _, _ = self.agent([execute(), failure], [ExecutionResult(stdout='@mean[1]', exit_code=0)])
            result = agent.run('task', [])
            self.assertEqual(result.status, 'model_error')
            self.assertEqual(result.llm_calls, 2)
            self.assertIsNone(result.usage.total_tokens)

    def test_timeout_and_sandbox_exception_are_feedback(self):
        for failure in [ExecutionResult(timed_out=True), RuntimeError('startup')]:
            agent, _, _ = self.agent([execute(), execute(), final()], [failure, ExecutionResult(stdout='@mean[1]', exit_code=0)])
            self.assertEqual(agent.run('task', []).execution_calls, 2)

    def test_truncation_and_reset_between_runs(self):
        agent, model, _ = self.agent([execute(), final(), execute(), final()], [
            ExecutionResult(stdout='x' * 200, exit_code=0), ExecutionResult(stdout='@mean[1]', exit_code=0)])
        agent.max_calls = 2
        first = agent.run('SECRET_TASK_A', [])
        self.assertEqual(first.status, 'invalid_answer')
        observation = next(e.data for e in first.trace if e.kind == 'execution')
        self.assertTrue(observation['stdout_truncated'])
        self.assertIn('[output truncated]', observation['stdout'])
        second = agent.run('TASK_B', [])
        self.assertNotIn('SECRET_TASK_A', str(model.requests[2][0]))
        self.assertEqual(second.llm_calls, 2)

    def test_all_failed_executions_never_request_invented_final(self):
        agent, model, _ = self.agent([execute()] * 5 + [final('@mean[999]')],
                                    [ExecutionResult(exit_code=1, stderr='missing values')] * 5)
        result = agent.run('task', [])
        self.assertEqual(result.status, 'execution_error')
        self.assertIsNone(result.answer)
        self.assertEqual(result.llm_calls, 5)
        self.assertEqual(len(model.requests), 5)
        self.assertEqual(result.usage.total_tokens, 75)

    def test_cannot_use_stale_success_after_failed_revision(self):
        agent, _, _ = self.agent([execute(), execute()], [
            ExecutionResult(stdout='@mean[1]', exit_code=0), ExecutionResult(exit_code=1)], calls=3)
        result = agent.run('task', [])
        self.assertEqual(result.status, 'execution_error')
        self.assertIsNone(result.answer)

    def test_evidence_mismatch_receives_feedback_then_can_recover(self):
        agent, model, _ = self.agent([execute(), final('@mean[999]'), final()],
                                    [ExecutionResult(stdout='@mean[1]', exit_code=0)])
        result = agent.run('task', [])
        self.assertEqual(result.status, 'completed')
        self.assertIn('Verification failed', str(model.requests[2][0]))
        checks = [e.data['passed'] for e in result.trace if e.kind == 'verification']
        self.assertEqual(checks, [False, True])

    def test_required_names_checked_without_labels(self):
        agent, _, _ = self.agent([execute(), final()],
                                    [ExecutionResult(stdout='@mean[1]', exit_code=0)], calls=2)
        packet = 'Answer format:\n@mean[value] @std[value]\n\nCSV path:\n/data/a.csv'
        self.assertEqual(agent.run(packet, []).status, 'invalid_answer')

    def test_invalid_config_and_unimplemented_memory(self):
        for calls in [True, 0, 1, 2.5]:
            with self.assertRaises(ValueError):
                self.agent([], calls=calls)
        with self.assertRaises(NotImplementedError):
            ReactAgent(None, None, {}, memory_enabled=True)


if __name__ == '__main__':
    unittest.main()
