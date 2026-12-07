"""Offline runner checks: dispatch, saved metrics and architecture isolation."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import MagicMock, patch

from core.schemas import AgentResult, TokenUsage
from examples import run_hard10 as runner


class Hard10RunnerTests(unittest.TestCase):
    def test_missing_image_reports_build_command(self):
        error = subprocess.CalledProcessError(1, ['docker'], stderr='No such image: test')
        with patch.object(runner.subprocess, 'run', side_effect=error):
            with self.assertRaisesRegex(SystemExit, 'docker build -t test'):
                runner.inspect_sandbox_image('test')

    def test_unavailable_daemon_preserves_error(self):
        error = subprocess.CalledProcessError(1, ['docker'], stderr='Cannot connect to daemon')
        with patch.object(runner.subprocess, 'run', side_effect=error):
            with self.assertRaisesRegex(SystemExit, 'Cannot connect to daemon'):
                runner.inspect_sandbox_image('test')

    def test_a2_dispatch_resume_and_cross_architecture_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / 'data/dabench'
            (data / 'da-dev-tables').mkdir(parents=True)
            (root / 'experiments').mkdir()
            (data / 'da-dev-tables/a.csv').write_text('x\n1\n')
            questions = [dict(id=i, question='Find mean', concepts=[], constraints='',
                              format='@mean[value]', file_name='a.csv', level='hard') for i in range(10)]
            (data / 'da-dev-questions.jsonl').write_text('\n'.join(map(json.dumps, questions)))
            (data / 'da-dev-labels.jsonl').write_text('\n'.join(json.dumps(
                {'id': i, 'common_answers': [['mean', '1']]}) for i in range(10)))
            (root / 'experiments/hard10.json').write_text(json.dumps(
                {'selected_ids': list(range(10)), 'run_cap': 10, 'architecture': 'A1'}))
            (root / 'config.json').write_text(json.dumps({
                'sandbox': {'image': 'test'},
                'a1': {'max_llm_calls': 1, 'max_execution_calls': 1},
                'react': {'max_llm_calls': 6, 'max_execution_calls': 5}}))
            output = root / 'output'
            with patch.object(runner, 'ROOT', root), patch.object(runner, 'digest', return_value='hash'), \
                 patch.object(runner, 'DockerSandbox'), patch.object(runner, 'VertexModelClient') as client, \
                 patch.object(runner.subprocess, 'run', return_value=MagicMock(stdout='sha256:test')), \
                 patch.object(runner, 'ReactAgent') as react, patch.object(runner, 'BaselineAgent') as baseline, \
                 patch('sys.argv', ['runner', '--architecture', 'A2', '--output-dir', str(output)]), \
                 contextlib.redirect_stdout(io.StringIO()):
                react.return_value.run.return_value = AgentResult(
                    status='completed', answer='@mean[1]', usage=TokenUsage(10, 2, 0, 12),
                    llm_calls=2, execution_calls=1)
                runner.main()
                self.assertEqual(react.return_value.run.call_count, 10)
                baseline.assert_not_called()
                report = json.loads((output / 'report.json').read_text())
                self.assertEqual(report['architecture'], 'A2')
                self.assertEqual(report['correct_questions'], 10)
                self.assertEqual(report['total_llm_calls'], 20)
                manifest = json.loads((output / 'run_manifest.json').read_text())
                self.assertEqual(manifest['selection']['max_llm_calls_per_question'], 6)
                client.reset_mock()
                runner.main()
                client.assert_not_called()  # Resume never repeats completed attempts.
                with patch('sys.argv', ['runner', '--architecture', 'A1', '--output-dir', str(output)]):
                    with self.assertRaisesRegex(ValueError, 'Manifest changed'):
                        runner.main()
                self.assertEqual(json.loads((output / 'q0.json').read_text())['architecture'], 'A2')


if __name__ == '__main__':
    unittest.main()
