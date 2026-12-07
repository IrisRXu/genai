import json
import unittest
from agents.react import ReactAgent
from agents.dabstep_verification import verify_evidence
from agents.dedicated_planner import FIELDS
from core.schemas import ExecutionResult
from tests.test_react import FakeModel, FakeSandbox, execute, final


class SemanticReviewTests(unittest.TestCase):
    def run_case(self, verdict, tail=(), cap=6):
        plan = dict.fromkeys(FIELDS, ['inspect'])
        review = {'verdict': verdict, 'reason': 'test evidence', 'check': 'measure excluded rows'}
        model = FakeModel([json.dumps(plan), execute(), final('1'), json.dumps(review), *tail])
        sandbox = FakeSandbox([ExecutionResult(stdout='DABSTEP_RESULT: '+json.dumps({'answer': n}), exit_code=0)
                               for n in ('1', '2')])
        agent = ReactAgent(model, sandbox, {'react': {'max_llm_calls':cap, 'max_execution_calls':5},
                           'execution_timeout_seconds':30}, upfront_planning=True, semantic_review=True,
                           final_validator=lambda s: None, evidence_validator=verify_evidence)
        return agent.run('Question', [])

    def test_accept(self):
        r = self.run_case('accept')
        self.assertEqual((r.answer,r.llm_calls), ('1',4))

    def test_repair(self):
        r = self.run_case('revise', [execute(), final('2')])
        self.assertEqual((r.answer,r.llm_calls,r.execution_calls), ('2',6,2))

    def test_changed_final_must_match(self):
        self.assertIsNone(self.run_case('revise',[execute(),final('3')]).answer)

    def test_no_repair_budget(self):
        self.assertEqual(self.run_case('revise',cap=4).status,'budget_exhausted')
