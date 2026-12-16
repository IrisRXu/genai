import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core.schemas import ExecutionResult
from examples.ask_csv import main, prepare_task
from tests.test_planner import message, plan
from tests.test_react import FakeModel, FakeSandbox, execute, final


class AskCsvTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.csv = Path(self.temp.name).resolve() / 'demo.csv'
        self.csv.write_text('region,sales\nEast,10\n', encoding='utf-8')

    def test_interactive_prepare_only(self):
        out = io.StringIO()
        with patch('builtins.input', side_effect=['Total sales?', 'Only East.']), \
                patch('examples.ask_csv.DockerSandbox') as sandbox, \
                patch('examples.ask_csv.VertexModelClient') as model, \
                contextlib.redirect_stdout(out):
            self.assertEqual(main(['--csv', str(self.csv), '--prepare-only']), 0)
        self.assertIn('Total sales?', out.getvalue())
        self.assertIn('Only East.', out.getvalue())
        self.assertIn('/data/demo.csv', out.getvalue())
        sandbox.assert_not_called()
        model.assert_not_called()

    def test_duplicate_mount_names_are_rejected(self):
        another = Path(self.temp.name) / 'other' / self.csv.name
        another.parent.mkdir()
        another.write_text('units\n5\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'basenames must be distinct'):
            prepare_task([self.csv, another], 'Total?', '')

    def test_cli_uses_real_controllers_and_prints_friendly_answer(self):
        script = 'print("@answer[10]")'
        done = plan('done', [1])
        done['steps'][0]['evidence_quote'] = '@answer[10]'
        for architecture, responses in (
            ('A2', [execute(script), final('@answer[10]')]),
            ('A3', [message('execute', plan(), script),
                    message('final', done, '@answer[10]')]),
        ):
            with self.subTest(architecture=architecture):
                model = FakeModel(responses)
                sandbox = FakeSandbox([ExecutionResult(stdout='@answer[10]', exit_code=0)])
                out, err = io.StringIO(), io.StringIO()
                with patch('examples.ask_csv.DockerSandbox', return_value=sandbox) as factory, \
                        patch('examples.ask_csv.VertexModelClient') as client, \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    client.return_value.__enter__.return_value = model
                    status = main(['--csv', str(self.csv), '--question', 'Total sales?',
                                   '--constraints', 'Only East.', '--architecture', architecture])
                self.assertEqual(status, 0, err.getvalue())
                self.assertEqual(out.getvalue(), 'Answer: 10\n')
                self.assertEqual(factory.call_args.kwargs['allowed_files'], [str(self.csv)])
                self.assertEqual(sandbox.requests[0][1], [str(self.csv)])
                self.assertIn('Only East.', str(model.requests[0]))
