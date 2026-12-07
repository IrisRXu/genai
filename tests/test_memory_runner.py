"""No-inference integration tests for memory manifests and resume isolation."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from agents.memory import publish_snapshot, sha256
from core.schemas import ExecutionResult
from evaluation.dabstep_dataset import DABStepTask
from examples import run_dabstep
from tests.test_memory import record, action
from tests.test_react import FakeModel, execute, final


class MemoryRunnerTests(unittest.TestCase):
    def test_run_resume_and_category_change_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('context', 'tasks', 'labels'):
                (root / name).mkdir()
            manual = root / 'context/manual.md'
            manual.write_text('manual')
            manifest = {'revision': 'fixture'}
            (root / 'manifest.json').write_text(json.dumps(manifest))
            (root / 'tasks/dev.jsonl').write_text('{}\n')
            (root / 'labels/dev.jsonl').write_text(json.dumps({'task_id': 'x', 'answer': '1'}) + '\n')
            snapshot = publish_snapshot(root / 'snapshots', [record()],
                                        source_hashes={'manual.md': sha256(manual.read_bytes())},
                                        development_ids=[], builder={'version': 'test'})
            output = root / 'runs'
            args = ['run', '--task-id', 'x', '--architecture', 'A2', '--output-dir', str(output),
                    '--memory-snapshot', str(snapshot)]
            client = Mock()
            client.__enter__ = Mock(return_value=FakeModel([
                action('memory_fetch', ids=['rule.range']), execute('print(1)'), final('1')]))
            client.__exit__ = Mock(return_value=False)
            sandbox = Mock()
            sandbox.execute.return_value = ExecutionResult(stdout='DABSTEP_RESULT: {"answer":"1"}', exit_code=0)
            with (patch.object(run_dabstep, 'DATA', root),
                  patch.object(run_dabstep, 'load_tasks', return_value={'x': DABStepTask('x', 'Question', '', 'hard')}),
                  patch.object(run_dabstep, 'prepare_context', return_value=([str(manual)], 'source context', manifest)),
                  patch.object(run_dabstep, 'DockerSandbox', return_value=sandbox),
                  patch.object(run_dabstep.subprocess, 'run', return_value=SimpleNamespace(stdout='image-id')),
                  patch.object(run_dabstep, 'VertexModelClient', return_value=client) as factory,
                  patch('sys.argv', args), redirect_stdout(io.StringIO())):
                run_dabstep.main()
                report = json.loads((output / 'report.json').read_text())
                self.assertEqual(report['conditions'], {'A2': 'A2+memory'})
                self.assertEqual(report['summary']['A2']['correct'], 1)
                self.assertEqual(report['summary']['A2']['model_calls'], 3)
                frozen = json.loads((output / 'run_manifest.json').read_text())
                self.assertEqual(frozen['evidence_policy'], 'dabstep-evidence-v3')
                self.assertTrue(frozen['memory']['auto_retrieve'])
                self.assertEqual(frozen['memory']['snapshot_id'], snapshot.name)
                self.assertIn('agents/memory.py', frozen['harness_sha256'])
                factory.reset_mock()
                run_dabstep.main()
                factory.assert_not_called()
                with patch('sys.argv', args + ['--memory-kinds', 'rule']):
                    with self.assertRaisesRegex(ValueError, 'Manifest changed'):
                        run_dabstep.main()
                with patch('sys.argv', args + ['--no-memory-prefetch']):
                    with self.assertRaisesRegex(ValueError, 'Manifest changed'):
                        run_dabstep.main()
                factory.assert_not_called()
                self.assertTrue((output / 'A2-qx.json').exists())

    def test_memory_flags_rejected_without_applicable_controller(self):
        for flags in (['--memory-kinds', 'rule'], ['--architecture', 'A1', '--memory-snapshot', '/unused']):
            with (self.subTest(flags=flags), patch('sys.argv', ['run', *flags]),
                  redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
                # Parser errors occur before context preparation or model construction.
                with (patch.object(run_dabstep, 'load_tasks', return_value={i: None for i in ('1305', '1753', '1871')}),
                      patch.object(run_dabstep, 'prepare_context') as prepare,
                      patch.object(run_dabstep, 'VertexModelClient') as client,
                      self.assertRaises(SystemExit)):
                    run_dabstep.main()
                prepare.assert_not_called()
                client.assert_not_called()


if __name__ == '__main__':
    unittest.main()
