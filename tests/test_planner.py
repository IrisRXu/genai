import json
import unittest
from copy import deepcopy
from unittest.mock import Mock

from agents.planner import Planner
from agents.react import ReactAgent, action_schema
from agents import dabstep_prompts
from agents.dabstep_verification import verify_evidence, POLICY_VERSION
from core.schemas import ExecutionResult, ModelResponse, TokenUsage


def plan(status='pending', evidence=None):
    return {'steps': [{'id': 's1', 'task': 'Compute result', 'depends_on': [],
                       'status': status, 'evidence': evidence or [],
                       'acceptance': 'Result printed', 'kind': 'deliverable',
                       'evidence_quote': '1' if status == 'done' else ''}], 'revision_reason': ''}


def message(action, state, payload):
    return ModelResponse(text=json.dumps({'action': action, 'plan': state,
        'code' if action == 'execute' else 'answer': payload}), usage=TokenUsage(10, 5, 0, 15))


class PlannerValidationTests(unittest.TestCase):
    def test_initial_plan_and_schema(self):
        planner = Planner()
        state = planner.validate(plan(), set())
        self.assertEqual(state.steps[0].status, 'pending')
        schema = planner.schema(action_schema(execute=True, final=False))
        self.assertIn('plan', schema['required'])
        self.assertNotIn('plan', action_schema(execute=True, final=False)['required'])

    def test_bad_graphs_and_size(self):
        for kind in ['cycle', 'unknown', 'duplicate', 'too_many', 'too_long', 'early_done']:
            value = plan()
            if kind == 'cycle': value['steps'][0]['depends_on'] = ['s1']
            if kind == 'unknown': value['steps'][0]['depends_on'] = ['missing']
            if kind == 'duplicate': value['steps'] *= 2
            if kind == 'too_many': value['steps'] *= 9
            if kind == 'too_long': value['steps'][0]['task'] = 'x' * 4100
            if kind == 'early_done': value = plan('done', [1])
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                Planner().validate(value, {1: {'stdout': '@mean[1]', 'stderr': ''}})

    def test_evidence_dependencies_and_removal(self):
        p = Planner()
        initial = plan()
        initial['steps'].append({'id': 's2', 'task': 'Check result', 'depends_on': ['s1'],
                                 'status': 'pending', 'evidence': [],
                                 'acceptance': 'Output checked', 'kind': 'analysis', 'evidence_quote': ''})
        p.state = p.validate(initial, set())
        for value in [plan('done', [1]), {**initial, 'steps': [initial['steps'][0],
                {**initial['steps'][1], 'status': 'done', 'evidence': [1], 'evidence_quote': '1'}]}]:
            with self.assertRaises(ValueError): p.validate(value, {1: {'stdout': '@mean[1]', 'stderr': ''}})
        for refs in [[2], [True], []]:
            value = deepcopy(initial)
            value['steps'][0].update(status='done', evidence=refs)
            with self.assertRaises(ValueError): p.validate(value, {1: {'stdout': '@mean[1]', 'stderr': ''}})

    def test_deliverable_and_acceptance_are_required(self):
        for field, value in [('kind', 'analysis'), ('acceptance', '')]:
            raw = plan()
            raw['steps'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                Planner().validate(raw, {})

    def test_quote_must_come_from_cited_observation(self):
        p = Planner()
        p.state = p.validate(plan(), {})
        observations = {1: {'stdout': 'Loaded successfully', 'stderr': ''},
                        2: {'stdout': '42', 'stderr': ''}}
        done = plan('done', [1])
        done['steps'][0]['evidence_quote'] = '42'
        with self.assertRaisesRegex(ValueError, 'exact evidence quote'):
            p.validate(done, observations)
        done['steps'][0]['evidence'] = [2]
        self.assertEqual(p.validate(done, observations).steps[0].status, 'done')

    def test_pending_repair_cannot_claim_completion_quote(self):
        raw = plan()
        raw['steps'][0]['evidence_quote'] = '42'
        with self.assertRaises(ValueError):
            Planner().validate(raw, {})

    def test_acceptance_change_requires_reopening(self):
        p = Planner()
        p.state = p.validate(plan(), {})
        raw = plan('done', [1])
        raw['steps'][0]['acceptance'] = 'Different requirement'
        raw['revision_reason'] = 'Revised requirement'
        with self.assertRaisesRegex(ValueError, 'reopened'):
            p.validate(raw, {1: {'stdout': '1'}})

    def test_revision_reason_and_transactional_parse(self):
        p = Planner()
        p.state = p.validate(plan(), set())
        revised = plan()
        revised['steps'][0]['task'] = 'Inspect missing values then compute'
        with self.assertRaises(ValueError): p.validate(revised, {1: {'stdout': '@mean[1]', 'stderr': ''}})
        revised['revision_reason'] = 'Observed missing values'
        p.state = p.validate(revised, {1: {'stdout': '@mean[1]', 'stderr': ''}})
        before = p.snapshot()
        with self.assertRaises(ValueError):
            p.parse(message('final', plan('done', [99]), '1').text, {1: {'stdout': '@mean[1]', 'stderr': ''}})
        self.assertEqual(p.snapshot(), before)


class PlannerLoopTests(unittest.TestCase):
    def run_agent(self, responses, executions, *, calls=6, native=False):
        llm, sandbox = Mock(), Mock()
        llm.generate.side_effect = responses
        sandbox.execute.side_effect = executions
        config = {'react': {'max_llm_calls': calls, 'max_execution_calls': 5},
                  'execution_timeout_seconds': 30, 'generation_settings': {}}
        kwargs = dict(system_instruction=dabstep_prompts.REACT,
                      evidence_validator=verify_evidence, verification_policy=POLICY_VERSION,
                      final_validator=dabstep_prompts.validate_final, allow_empty_final=True) if native else {}
        agent = ReactAgent(llm, sandbox, config, planning_enabled=True, **kwargs)
        return agent, llm, sandbox

    def test_one_execution_can_complete_multiple_steps(self):
        initial = plan()
        initial['steps'].append({'id': 's2', 'task': 'Check output', 'depends_on': ['s1'],
                                 'status': 'pending', 'evidence': [],
                                 'acceptance': 'Output checked', 'kind': 'analysis', 'evidence_quote': ''})
        done = deepcopy(initial)
        for step in done['steps']: step.update(status='done', evidence=[1], evidence_quote='1')
        agent, llm, _ = self.run_agent([message('execute', initial, 'print(1)'),
            message('final', done, '@mean[1]')], [ExecutionResult(stdout='@mean[1]', exit_code=0)])
        result = agent.run('task', [])
        self.assertEqual(result.status, 'completed')
        self.assertEqual((result.llm_calls, result.execution_calls, result.usage.total_tokens), (2, 1, 30))
        self.assertEqual(len([e for e in result.trace if e.kind == 'plan']), 2)
        self.assertIn('observation_id', str(llm.generate.call_args_list[1]))

    def test_incomplete_final_rejected(self):
        agent, _, _ = self.run_agent([message('execute', plan(), 'print(1)'),
            message('final', plan(), '@mean[1]')], [ExecutionResult(stdout='@mean[1]', exit_code=0)], calls=2)
        self.assertEqual(agent.run('task', []).status, 'invalid_answer')

    def test_failed_evidence_is_rejected_then_recovery(self):
        agent, _, sandbox = self.run_agent([
            message('execute', plan(), 'bad()'), message('final', plan('done', [1]), '@mean[1]'),
            message('execute', plan(), 'fixed()'), message('final', plan('done', [3]), '@mean[1]')],
            [ExecutionResult(exit_code=1), ExecutionResult(stdout='@mean[1]', exit_code=0)])
        result = agent.run('task', [])
        self.assertEqual(result.status, 'completed')
        self.assertEqual(sandbox.execute.call_count, 2)
        self.assertIn('Evidence', str([e.data for e in result.trace if e.kind == 'validation']))

    def test_plan_does_not_bypass_dabench_verification(self):
        agent, _, _ = self.run_agent([message('execute', plan(), 'print(1)'),
            message('final', plan('done', [1]), '@mean[999]')],
            [ExecutionResult(stdout='@mean[1]', exit_code=0)], calls=2)
        self.assertEqual(agent.run('task', []).status, 'invalid_answer')

    def test_native_output_and_reset(self):
        agent, llm, _ = self.run_agent([
            message('execute', plan(), 'print(1)'), message('final', plan('done', [1]), '1'),
            message('execute', plan(), 'print(1)'), message('final', plan('done', [1]), '1')],
            [ExecutionResult(stdout='DABSTEP_RESULT: {"answer":"1"}', exit_code=0)] * 2, native=True)
        self.assertEqual(agent.run('FIRST_TASK', []).answer, '1')
        self.assertEqual(agent.run('SECOND_TASK', []).answer, '1')
        self.assertNotIn('FIRST_TASK', str(llm.generate.call_args_list[2]))
        self.assertIn('Current validated plan: null', str(llm.generate.call_args_list[2]))

    def test_missing_plan_consumes_call_without_execution(self):
        agent, _, sandbox = self.run_agent([
            ModelResponse(text='{"action":"execute","code":"bad()"}'),
            message('execute', plan(), 'print(1)'), message('final', plan('done', [2]), '@mean[1]')],
            [ExecutionResult(stdout='@mean[1]', exit_code=0)])
        result = agent.run('task', [])
        self.assertEqual(result.status, 'completed')
        self.assertEqual((result.llm_calls, sandbox.execute.call_count), (3, 1))
