"""Native-answer evidence checks without labels, model calls, or Docker."""
from dataclasses import asdict
import json
import unittest

from agents.dabstep_verification import verify_evidence, validate_answer_script, POLICY_VERSION
from agents import dabstep_prompts
from agents.react import ReactAgent
from core.schemas import ExecutionResult
from tests.test_react import FakeModel, FakeSandbox, execute, final
from tests.test_planner import plan, message


def artifact(answer):
    return 'DABSTEP_RESULT: ' + json.dumps({'answer': answer}) + '\n'


class NativeEvidenceTests(unittest.TestCase):
    def verify(self, answer, stdout, **changes):
        values = {'stdout': stdout, 'exit_code': 0, **changes}
        return verify_evidence(answer, asdict(ExecutionResult(**values)))

    def test_native_formats_and_explicit_empty_string(self):
        for answer in ['0.123217', '-0.5', 'NL', 'yes', '3, 1, 2', '', 'line1\nline2']:
            with self.subTest(answer=answer):
                self.assertTrue(self.verify(answer, artifact(answer)).passed)
        self.assertFalse(self.verify('', '').passed)

    def test_no_diagnostic_or_unmarked_answer_counts_as_result(self):
        for stdout in ['Loaded successfully', 'Done writing helper', '1', '',
                       artifact('1') + artifact('1'), 'DABSTEP_RESULT:\n' + artifact('1'),
                       'DABSTEP_RESULT: {"answer":1}',
                       'DABSTEP_RESULT: {"answer":"1","answer":"1"}',
                       'DABSTEP_RESULT: {"answer":"1","debug":true}',
                       'DABSTEP_RESULT: not-json']:
            with self.subTest(stdout=stdout):
                self.assertFalse(self.verify('1', stdout).passed)

    def test_diagnostics_around_single_marker(self):
        self.assertTrue(self.verify("1", "before\n" + artifact("1") + "after").passed)

    def test_exact_match_and_success_required(self):
        self.assertFalse(self.verify('1.0', artifact('1')).passed)
        self.assertFalse(self.verify('-1', artifact('1')).passed)
        for changes in ({'exit_code': 1}, {'timed_out': True}, {'error': 'cleanup failed'},
                        {'stdout_truncated': True}):
            self.assertFalse(self.verify('1', artifact('1'), **changes).passed)
        self.assertFalse(verify_evidence('1', None).passed)

    def agent(self, responses, observations, *, planning=False, calls=6):
        model, sandbox = FakeModel(responses), FakeSandbox(observations)
        agent = ReactAgent(model, sandbox,
            {'react': {'max_llm_calls': calls, 'max_execution_calls': 5}, 'execution_timeout_seconds': 30},
            system_instruction=dabstep_prompts.REACT, final_validator=dabstep_prompts.validate_final,
            evidence_validator=verify_evidence, code_validator=validate_answer_script,
            verification_policy=POLICY_VERSION,
            allow_empty_final=True, planning_enabled=planning)
        return agent, model

    def test_repair_unsupported_final_within_existing_budget(self):
        agent, model = self.agent([execute(), final('42'), execute(), final('42')], [
            ExecutionResult(stdout='Done writing helper', exit_code=0),
            ExecutionResult(stdout=artifact('42'), exit_code=0)])
        result = agent.run('task', [])
        self.assertEqual((result.status, result.llm_calls, result.execution_calls), ('completed', 4, 2))
        self.assertIn('DABSTEP_RESULT', str(model.requests[2]))
        checks = [e.data for e in result.trace if e.kind == 'verification']
        self.assertEqual([c['passed'] for c in checks], [False, True])
        self.assertTrue(all(c['policy'] == POLICY_VERSION for c in checks))

    def test_planner_quote_is_not_final_answer_evidence(self):
        done = plan('done', [1])
        done['steps'][0]['evidence_quote'] = 'Loaded successfully'
        agent, _ = self.agent([message('execute', plan(), 'pass'),
                               message('final', done, '-156.45')],
                              [ExecutionResult(stdout='Loaded successfully', exit_code=0)],
                              planning=True, calls=2)
        result = agent.run('task', [])
        self.assertEqual(result.status, 'invalid_answer')
        self.assertIsNone(result.answer)

    def test_literal_fallback_is_rejected_before_execution(self):
        bad = "import json\nprint('DABSTEP_RESULT: ' + json.dumps({'answer': 'Not Applicable'}))"
        empty = """print('DABSTEP_RESULT: {"answer": ""}')"""
        good = ("rows = load_rows()\nanswer = format_rows(rows) if rows else ''\n"
                "print('DABSTEP_RESULT: ' + json.dumps({'answer': answer}))")
        self.assertIsNotNone(validate_answer_script(empty))
        self.assertIsNone(validate_answer_script(good))
        agent, model = self.agent([execute(bad), execute(good), final('')], [
            ExecutionResult(stdout=artifact(''), exit_code=0)])
        result = agent.run('task', [])
        self.assertEqual((result.status, result.llm_calls, result.execution_calls), ('completed', 3, 1))
        self.assertIn('hardcoded', str(model.requests[1]))

    def test_failed_plan_evidence_does_not_block_repair_code(self):
        premature = plan('done', [1])
        complete = plan('done', [2])
        complete['steps'][0]['evidence_quote'] = artifact('42').strip()
        agent, _ = self.agent([
            message('execute', plan(), 'bad()'),
            message('execute', premature, 'fixed()'),
            message('final', complete, '42'),
        ], [ExecutionResult(exit_code=1), ExecutionResult(stdout=artifact('42'), exit_code=0)],
            planning=True, calls=3)
        result = agent.run('task', [])
        self.assertEqual((result.status, result.execution_calls), ('completed', 2))
        repair_plan = next(e.data['plan'] for e in result.trace if e.kind == 'plan' and e.step == 2)
        self.assertEqual(repair_plan['steps'][0]['status'], 'pending')
        self.assertEqual(repair_plan['steps'][0]['evidence'], [])

    def test_later_diagnostic_invalidates_old_answer(self):
        agent, _ = self.agent([execute(), execute(), final('1')], [
            ExecutionResult(stdout=artifact('1'), exit_code=0),
            ExecutionResult(stdout='Done writing helper', exit_code=0)], calls=3)
        self.assertEqual(agent.run('task', []).status, 'invalid_answer')


if __name__ == '__main__':
    unittest.main()
