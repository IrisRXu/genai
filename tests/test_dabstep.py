"""Native-output adapters, exact upstream parity, and context isolation."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from agents.baseline import BaselineAgent, _validate_stdout
from agents.react import ReactAgent
from agents import dabstep_prompts
from agents.dabstep_verification import verify_evidence, POLICY_VERSION
from core.sandbox import DockerSandbox
from core.schemas import ExecutionResult, ModelResponse, parse_action
from evaluation.dabstep_dataset import ROOT as DATA, load_tasks, prepare_context, render_task
from evaluation.dabstep_evaluator import score
from vendor.dabstep.scorer import question_scorer

ROOT = Path(__file__).resolve().parents[1]


class DABStepTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'config.json').read_text())

    def test_native_baseline_output_one_call(self):
        llm, sandbox = Mock(), Mock()
        llm.generate.return_value = ModelResponse(text='{"action":"execute","code":"print(0.12)"}')
        sandbox.execute.return_value = ExecutionResult(stdout='0.12\n', exit_code=0)
        result = BaselineAgent(llm, sandbox, self.config,
                               system_instruction=dabstep_prompts.BASELINE,
                               answer_validator=dabstep_prompts.validate_stdout).run('native task', [])
        self.assertEqual((result.status, result.answer), ('completed', '0.12'))
        self.assertEqual((result.llm_calls, result.execution_calls), (1, 1))
        self.assertEqual(llm.generate.call_args.kwargs['messages'][0]['content'], dabstep_prompts.BASELINE)

    def test_native_react_repairs_and_finishes_without_at_wrapper(self):
        llm, sandbox = Mock(), Mock()
        llm.generate.side_effect = [ModelResponse(text=json.dumps(a)) for a in (
            {'action': 'execute', 'code': 'bad()'}, {'action': 'execute', 'code': 'print("E:13.57")'},
            {'action': 'final', 'answer': 'E:13.57'},
        )]
        sandbox.execute.side_effect = [ExecutionResult(exit_code=1, stderr='NameError'),
            ExecutionResult(exit_code=0, stdout='DABSTEP_RESULT: {"answer":"E:13.57"}')]
        result = ReactAgent(llm, sandbox, self.config, system_instruction=dabstep_prompts.REACT,
                            final_validator=dabstep_prompts.validate_final, allow_empty_final=True,
                            evidence_validator=verify_evidence, verification_policy=POLICY_VERSION).run('task', [])
        self.assertEqual((result.status, result.answer), ('completed', 'E:13.57'))
        self.assertEqual((result.llm_calls, result.execution_calls), (3, 2))
        self.assertIn('NameError', str(llm.generate.call_args_list[1]))

    def test_empty_native_final_does_not_relax_default_parser(self):
        text = '{"action":"final","answer":""}'
        with self.assertRaises(ValueError):
            parse_action(text)
        self.assertEqual(parse_action(text, allow_empty_answer=True).answer, '')
        with self.assertRaises(ValueError):
            parse_action('{"action":"execute","code":""}', allow_empty_answer=True)
        llm, sandbox = Mock(), Mock()
        llm.generate.side_effect = [ModelResponse(text='{"action":"execute","code":"pass"}'), ModelResponse(text=text)]
        sandbox.execute.return_value = ExecutionResult(exit_code=0, stdout='DABSTEP_RESULT: {"answer":""}')
        result = ReactAgent(llm, sandbox, self.config, final_validator=dabstep_prompts.validate_final,
                            allow_empty_final=True, evidence_validator=verify_evidence,
                            verification_policy=POLICY_VERSION).run('empty-list task', [])
        self.assertEqual((result.status, result.answer), ('completed', ''))

    def test_period_regression_for_dabench_529(self):
        self.assertIsNone(_validate_stdout('@r[0.31], @p[0.0000], @kind[nonlinear].\n', 'task'))
        self.assertIsNotNone(_validate_stdout('The answer is @r[0.31].', 'task'))

    def test_scorer_parity_and_failures_count(self):
        for answer, gold in [('0.120132', '0.120132'), ('yes', 'Yes'), ('2, 1', '1, 2'), ('wrong', 'NL'), ('', '')]:
            with self.subTest(answer=answer):
                self.assertEqual(score('x', answer, {'task_id': 'x', 'answer': gold}, completed=True)['correct'], question_scorer(answer, gold))
        self.assertFalse(score('x', '', {'task_id': 'x', 'answer': ''}, completed=False)['correct'])
        self.assertFalse(score('x', None, {'task_id': 'x', 'answer': ''}, completed=False)['correct'])

    def test_upstream_sign_weakness_is_visible_without_changing_score(self):
        result = score('x', '1.2', {'task_id': 'x', 'answer': '-1.2'}, completed=True)
        self.assertTrue(result['correct'])  # Preserved upstream behavior, not endorsed.
        self.assertFalse(result['numeric_diagnostic']['same_sign'])

    def test_non_csv_mounts_require_explicit_allowlist(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manual, fees, labels = [root / n for n in ('manual.md', 'fees.json', 'labels.json')]
            for path in (manual, fees, labels):
                path.write_text('{}')
            with self.assertRaises(ValueError):
                DockerSandbox(allowed_root=root, allowed_extensions=('.json', '.md'))
            sandbox = DockerSandbox(allowed_root=root, allowed_extensions=('.json', '.md'),
                                    allowed_files=[str(manual), str(fees)])
            self.assertEqual(len(sandbox._files([str(manual), str(fees)])), 2)
            with self.assertRaises(ValueError):
                sandbox._files([str(labels)])
            with self.assertRaises(ValueError):
                DockerSandbox(allowed_root=root)._files([str(fees)])

    def test_loader_never_reads_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tasks').mkdir()
            record = {'task_id': '1', 'question': 'q', 'guidelines': 'g', 'level': 'hard'}
            (root / 'tasks/dev.jsonl').write_text(json.dumps(record) + '\n')
            self.assertEqual(load_tasks(root)['1'].question, 'q')
            record['answer'] = 'secret'
            (root / 'tasks/dev.jsonl').write_text(json.dumps(record) + '\n')
            with self.assertRaises(ValueError):
                load_tasks(root)

    def test_upstream_scorer_bytes_are_pinned(self):
        provenance = json.loads((ROOT / 'vendor/dabstep/provenance.json').read_text())
        expected = next(a['sha256'] for a in provenance['assets'] if a['path'].endswith('/scorer.py'))
        self.assertEqual(hashlib.sha256((ROOT / 'vendor/dabstep/scorer.py').read_bytes()).hexdigest(), expected)


@unittest.skipUnless((DATA / 'context/payments.csv').exists(), 'Download pinned context first')
class DABStepDataTests(unittest.TestCase):
    def test_identical_context_no_gold_fields_and_full_documents(self):
        files, context, manifest = prepare_context()
        tasks = load_tasks()
        self.assertEqual(len(files), 7)
        self.assertEqual(len(tasks), 10)
        self.assertEqual({Path(p).suffix for p in files}, {'.csv', '.json', '.md'})
        self.assertTrue(all(Path(p).parent == (DATA / 'context').resolve() for p in files))
        self.assertIn((DATA / 'context/manual.md').read_text(), context)
        self.assertIn((DATA / 'context/payments-readme.md').read_text(), context)
        packet_a1 = render_task(tasks['1305'], context)
        packet_a2 = render_task(tasks['1305'], context)
        self.assertEqual(packet_a1, packet_a2)
        self.assertNotIn('labels/dev.jsonl', packet_a1)
        self.assertNotIn('upstream/dev.jsonl', packet_a1)
        self.assertIn(manifest['revision'], json.dumps(manifest))


@unittest.skipUnless(os.environ.get('GENAI_DOCKER_TESTS') == '1', 'Opt in to real Docker checks')
class DABStepDockerTests(unittest.TestCase):
    def test_real_native_context_access_readonly_and_no_labels(self):
        files, _, _ = prepare_context()
        sandbox = DockerSandbox(allowed_root=DATA / 'context',
                                allowed_extensions=('.csv', '.json', '.md'), allowed_files=files)
        code = (
            'import json, os, pandas as pd\n'
            f'assert sorted(os.listdir("/data")) == {sorted(Path(p).name for p in files)!r}\n'
            'assert len(json.load(open("/data/fees.json"))) == 1000\n'
            'assert len(pd.read_csv("/data/payments.csv")) > 100000\n'
            'assert "Understanding Payment Processing Fees" in open("/data/manual.md").read()\n'
            'try:\n'
            '    open("/data/fees.json", "w")\n'
            'except OSError: pass\n'
            'else: raise AssertionError("JSON was writable")\n'
            'assert not os.path.exists("/data/dev.jsonl")\n'
            'print("native-context-ok")\n'
        )
        result = sandbox.execute(code, files, 30)
        self.assertTrue(result.succeeded, result.error or result.stderr)
        self.assertEqual(result.stdout.strip(), 'native-context-ok')
        denied = sandbox.execute('print("forbidden")', [str(DATA / 'labels/dev.jsonl')], 30)
        self.assertIsNotNone(denied.error)
        self.assertIsNone(denied.exit_code)


if __name__ == '__main__':
    unittest.main()
