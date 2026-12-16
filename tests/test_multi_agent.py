import json
import unittest
from unittest.mock import Mock

from agents import dedicated_planner
from agents.multi_agent import MultiAgent, executed_answer, helper_source, valid_brief
from core.schemas import ExecutionResult, ModelResponse


BRIEF = dict(metric='domain-note', population='transactions', sources=['manual.md'],
             rules=['one row per payment'], missing_information='')


class IndependentExecutionTests(unittest.TestCase):
    def solve(self, *outputs, select=None):
        llm, sandbox = Mock(), Mock()
        scripts = [{'code': f'x = {i} # script-{i}'} for i in range(len(outputs))]
        if len(outputs) > 1 and None not in outputs[:2] and outputs[0] != outputs[1]:
            for script in scripts[2:]:
                script.update(choice='recompute', reason='Mismatch in source filters')
        if select:
            scripts.append({'choice': select, 'reason': 'Coverage matches', 'code': ''})
        plan = {name: ['plan-note'] for name in dedicated_planner.FIELDS}
        llm.generate.side_effect = [
            ModelResponse(text=json.dumps(obj)) for obj in
            [BRIEF, plan] + scripts
        ]
        sandbox.execute.side_effect = [
            ExecutionResult(exit_code=1, stderr='bad script') if value is None else
            ExecutionResult(exit_code=0, stdout='DABSTEP_RESULT: ' + json.dumps({'answer': value}))
            for value in outputs
        ]
        config = {'react': {'max_llm_calls': 6, 'max_execution_calls': 5},
                  'execution_timeout_seconds': 30}
        result = MultiAgent(llm, sandbox, config).run(
            'question\n\nAnswer guidelines: solver-only\n\nAvailable read-only files and metadata: docs',
            ['manual.md'])
        self.messages = [c.args[0][1]['content'] for c in llm.generate.call_args_list]
        return result

    def test_blind_verification_and_reconciliation(self):
        result = self.solve('candidate', 'alternative', 'corrected')
        self.assertEqual(result.answer, 'corrected')
        self.assertNotIn('solver-only', self.messages[0])
        self.assertIn('solver-only', self.messages[1])
        self.assertIn('domain-note', self.messages[1])
        self.assertIn('plan-note', self.messages[2])
        for text in ('candidate', 'domain-note', 'plan-note', 'script-0'):
            self.assertNotIn(text, self.messages[3])
        for text in ('candidate', 'alternative', 'script-0', 'script-1'):
            self.assertIn(text, self.messages[4])

    def test_empty_agreement(self):
        result = self.solve('', '')
        self.assertEqual((result.answer, result.llm_calls, result.execution_calls), ('', 4, 2))

    def test_retry_still_blind(self):
        result = self.solve('candidate', None, 'candidate')
        self.assertIn('bad script', self.messages[4])
        self.assertNotIn('candidate', self.messages[4])
        self.assertEqual(result.llm_calls, 5)

    def test_failed_reconciliation_falls_back_to_executed_candidate(self):
        result = self.solve('one', 'two', None, None)
        self.assertEqual((result.answer, result.llm_calls), ('one', 6))
        self.assertIn('without agreement', result.trace[-1].data['reason'])

    def test_no_execution_evidence(self):
        result = self.solve(None, None, None, None)
        self.assertIsNone(result.answer)
        self.assertEqual(result.status, 'execution_error')
        self.assertEqual(result.llm_calls, 6)

    def test_select_existing_evidence(self):
        result = self.solve('one', 'two', select='verifier')
        self.assertEqual((result.answer, result.execution_calls), ('two', 2))
        self.assertEqual(result.trace[-1].data['execution_step'], 4)

    def test_failed_coder_repair_cannot_see_verifier(self):
        result = self.solve(None, 'hidden', 'hidden')
        self.assertNotIn('hidden', self.messages[4])
        self.assertIn('bad script', self.messages[4])
        self.assertEqual(result.answer, 'hidden')

    def test_unsupported_results(self):
        marker = 'DABSTEP_RESULT: {"answer": "x"}'
        data = dict(stdout=marker, exit_code=0)
        for overrides in (dict(stdout_truncated=True), dict(exit_code=1), dict(stdout=marker+'\n'+marker),
                          dict(stdout='DABSTEP_RESULT: {"answer":"x","answer":"x"}')):
            self.assertIsNone(executed_answer({**data, **overrides}))

    def test_do_not_execute_untrusted_snapshot_code(self):
        memory = Mock()
        memory.fetch.return_value = {'records': [{'body': 'print("untrusted")'}]}
        self.assertEqual(helper_source(memory), '')
        memory.fetch.side_effect = ValueError('disabled')
        self.assertEqual(helper_source(memory), '')

    def test_domain_contract(self):
        self.assertTrue(valid_brief(BRIEF, ['manual.md']))
        for brief in ({'rules': 'Not Applicable'}, dict(BRIEF, metric='Not Applicable'),
                      dict(BRIEF, sources=['unknown.csv']), dict(BRIEF, rules='NL')):
            self.assertFalse(valid_brief(brief, ['manual.md']))
