import json
import unittest

from agents.dedicated_planner import FIELDS, INSTRUCTIONS
from agents.react import ReactAgent
from core.schemas import ExecutionResult
from tests.test_react import FakeModel, FakeSandbox, execute, final


class DedicatedPlannerTests(unittest.TestCase):
    def test_plan_is_separate_and_charged_to_shared_budget(self):
        plan = dict.fromkeys(FIELDS, [])
        plan.update(sources=['payments.csv amount'], answer_format=['number'],
                    checks=['Check input row count'])
        model = FakeModel([json.dumps(plan), execute(), final()])
        sandbox = FakeSandbox([ExecutionResult(stdout='@mean[1]', exit_code=0)])
        agent = ReactAgent(model, sandbox, {
            'react': {'max_llm_calls': 3, 'max_execution_calls': 5},
            'execution_timeout_seconds': 30,
        }, upfront_planning=True)

        result = agent.run('Calculate mean', [])
        self.assertEqual((result.status, result.llm_calls, result.execution_calls), ('completed', 3, 1))
        self.assertEqual(model.requests[0][0][0]['content'], INSTRUCTIONS)
        self.assertIn('Check input row count', str(model.requests[1][0]))
        self.assertEqual(model.requests[2][1]['required'], ['action', 'answer'])
        self.assertEqual([event.step for event in result.trace if event.kind == 'plan'], [1])
