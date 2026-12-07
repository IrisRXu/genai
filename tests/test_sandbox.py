"""Offline checks; real Docker checks opt in with GENAI_DOCKER_TESTS=1."""
import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from core.sandbox import DockerSandbox, ROOT, _BoundedOutput

CSV = ROOT / 'data/dabench/da-dev-tables/test_ave.csv'


class SandboxTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.csv = self.root / 'input.csv'
        self.csv.write_text('x\n1\n')
        self.sandbox = DockerSandbox(allowed_root=self.root)

    def test_rejects_labels_external_files_and_duplicate_names(self):
        label = self.root / 'labels.jsonl'
        label.write_text('{}')
        for paths in ([str(label)], [str(ROOT / 'config.json')],
                      [str(self.csv), str(self.csv)]):
            with self.subTest(paths=paths), patch('core.sandbox.subprocess.run') as run:
                result = self.sandbox.execute('print(1)', paths, 5)
                self.assertIsNotNone(result.error)
                run.assert_not_called()
        outside = self.root / 'escape.csv'
        outside.symlink_to(ROOT / 'config.json')
        with self.assertRaises(ValueError):
            self.sandbox._files([str(outside)])

    def test_enforces_docker_controls_and_mounts_only_approved_files(self):
        self.sandbox.image_id = 'sha256:test'
        args = self.sandbox._create_args('container', '/private/tmp/script.py', [self.csv])
        for flag in ('--network=none', '--read-only', '--user=10001:10001',
                     '--cap-drop=ALL', '--security-opt=no-new-privileges',
                     '--log-driver=none', '--pull=never'):
            self.assertIn(flag, args)
        self.assertIn('--memory-swap', args)
        self.assertIn('--pids-limit', args)
        self.assertIn('--cpus', args)
        mounts = [args[i + 1] for i, value in enumerate(args) if value == '--mount']
        self.assertEqual(len(mounts), 2)
        self.assertTrue(all(m.endswith(',readonly') for m in mounts))
        self.assertEqual(args[-1], 'sha256:test')

    def test_bounded_unicode_output_and_explicit_marker(self):
        output = _BoundedOutput(10)
        output.drain(io.BytesIO(('你' * 5000).encode()))
        self.assertEqual(output.text, '你' * 10)
        self.assertTrue(output.truncated)
        self.assertIn('[output truncated]', output.render())

    def test_missing_docker_returns_failure_without_host_fallback(self):
        with patch('core.sandbox.subprocess.run', side_effect=FileNotFoundError('docker')), \
                patch('core.sandbox.subprocess.Popen') as popen:
            result = self.sandbox.execute('print(1)', [str(self.csv)], 5)
        self.assertIn('FileNotFoundError', result.error)
        self.assertIsNone(result.exit_code)
        popen.assert_not_called()

    def mock_process(self):
        process = MagicMock()
        process.stdout = io.BytesIO(b'partial output\n')
        process.stderr = io.BytesIO(b'')
        return process

    def test_timeout_force_removes_container_and_preserves_output(self):
        self.sandbox.image_id = 'sha256:test'
        process = self.mock_process()
        process.wait.side_effect = [subprocess.TimeoutExpired('docker start', 1), 0]
        with patch.object(self.sandbox, '_control', return_value='id') as control, \
                patch('core.sandbox.subprocess.Popen', return_value=process):
            result = self.sandbox.execute('while True: pass', [str(self.csv)], 1)
        self.assertTrue(result.timed_out)
        self.assertIsNone(result.exit_code)
        self.assertEqual(result.stdout, 'partial output\n')
        self.assertTrue(any(call.args[:2] == ('rm', '--force') for call in control.call_args_list))

    def test_nonzero_python_exit_is_separate_from_infrastructure_error(self):
        self.sandbox.image_id = 'sha256:test'
        process = self.mock_process()
        with patch.object(self.sandbox, '_control', side_effect=[
            'id', json.dumps({'Running': False, 'ExitCode': 7, 'Error': ''}), 'id',
        ]), patch('core.sandbox.subprocess.Popen', return_value=process):
            result = self.sandbox.execute('raise SystemExit(7)', [str(self.csv)], 5)
        self.assertEqual(result.exit_code, 7)
        self.assertIsNone(result.error)
        self.assertFalse(result.succeeded)

    def test_cleanup_failures_are_visible(self):
        self.sandbox.image_id = 'sha256:test'
        with patch.object(self.sandbox, '_control', side_effect=[
            'id', json.dumps({'Running': False, 'ExitCode': 0}), RuntimeError('daemon unavailable'),
        ]), patch('core.sandbox.subprocess.Popen', return_value=self.mock_process()):
            result = self.sandbox.execute('print(1)', [str(self.csv)], 5)
        self.assertIn('Container cleanup failed', result.error)
        self.assertFalse(result.succeeded)


@unittest.skipUnless(os.environ.get('GENAI_DOCKER_TESTS') == '1', 'Opt in to real Docker checks')
class DockerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sandbox = DockerSandbox()

    def execute(self, code, timeout=10):
        result = self.sandbox.execute(code, [str(CSV)], timeout)
        self.assertIsNone(result.error, result.error)
        return result

    def test_question_zero_and_pinned_libraries(self):
        result = self.execute(
            'import pandas as pd, numpy as np, scipy, sys\n'
            'assert sys.version_info[:3] == (3, 11, 11)\n'
            'assert (pd.__version__, np.__version__, scipy.__version__) == ("2.2.3", "2.2.6", "1.15.3")\n'
            'mean = pd.read_csv("/data/test_ave.csv")["Fare"].mean()\n'
            'print(f"@mean_fare[{mean:.2f}]")\n'
        )
        self.assertTrue(result.succeeded, result.stderr)
        self.assertEqual(result.stdout.strip(), '@mean_fare[34.65]')

    def test_nonroot_readonly_filesystem_data_and_mount_scope(self):
        before = hashlib.sha256(CSV.read_bytes()).hexdigest()
        result = self.execute(
            'import os\n'
            'assert os.getuid() == 10001\n'
            'assert os.listdir("/data") == ["test_ave.csv"]\n'
            'assert not os.path.exists("/var/run/docker.sock")\n'
            'assert not any(k in os.environ for k in ("GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_API_KEY", "GEMINI_API_KEY"))\n'
            'for path in ("/data/test_ave.csv", "/etc/new-file", "/runner/task.py"):\n'
            '    try:\n'
            '        with open(path, "w") as f: f.write("bad")\n'
            '    except OSError: pass\n'
            '    else: raise AssertionError(path + " was writable")\n'
            'with open("/tmp/allowed", "w") as f: f.write("ok")\n'
            'status = open("/proc/self/status").read()\n'
            'assert "NoNewPrivs:\\t1" in status\n'
            'assert "CapEff:\\t0000000000000000" in status\n'
            'print("isolated")\n'
        )
        self.assertTrue(result.succeeded, result.stderr)
        self.assertEqual(hashlib.sha256(CSV.read_bytes()).hexdigest(), before)

    def test_disabled_external_network(self):
        result = self.execute(
            'import socket\n'
            'try:\n'
            '    socket.create_connection(("1.1.1.1", 443), timeout=1)\n'
            'except OSError: print("blocked")\n'
            'else: raise AssertionError("External network accessible")\n'
        )
        self.assertTrue(result.succeeded, result.stderr)
        self.assertEqual(result.stdout.strip(), 'blocked')

    def test_fresh_process_and_no_artifact_persistence(self):
        first = self.execute('x = 123\nopen("/tmp/previous-task", "w").write("x")')
        self.assertTrue(first.succeeded, first.stderr)
        second = self.execute('import os\nassert "x" not in globals()\nassert not os.path.exists("/tmp/previous-task")')
        self.assertTrue(second.succeeded, second.stderr)

    def test_timeout_stops_child_processes_and_removes_container(self):
        result = self.execute(
            'import subprocess, sys, time\n'
            'subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])\n'
            'print("started", flush=True)\n'
            'time.sleep(60)\n', timeout=2,
        )
        self.assertTrue(result.timed_out)
        self.assertIn('started', result.stdout)

    def test_stdout_stderr_bounds_and_python_errors(self):
        result = self.execute('import sys\nprint("x" * 100000)\nprint("y" * 100000, file=sys.stderr)\nraise RuntimeError("intentional")')
        self.assertEqual(result.exit_code, 1)
        self.assertTrue(result.stdout_truncated)
        self.assertTrue(result.stderr_truncated)
        self.assertLess(len(result.stdout), 8100)
        self.assertLess(len(result.stderr), 8100)

    def test_memory_cpu_process_and_tmp_limits(self):
        result = self.execute(
            'from pathlib import Path\n'
            'assert int(Path("/sys/fs/cgroup/memory.max").read_text()) == 512 * 1024**2\n'
            'assert int(Path("/sys/fs/cgroup/pids.max").read_text()) == 64\n'
            'assert Path("/sys/fs/cgroup/memory.swap.max").read_text().strip() == "0"\n'
            'quota, period = map(int, Path("/sys/fs/cgroup/cpu.max").read_text().split())\n'
            'assert quota / period == 1\n'
            'import os\n'
            'stat = os.statvfs("/tmp")\n'
            'assert stat.f_blocks * stat.f_frsize == 64 * 1024**2\n'
        )
        self.assertTrue(result.succeeded, result.stderr)

    @classmethod
    def tearDownClass(cls):
        # Inspect only; never delete containers owned by another run.
        result = subprocess.run(
            ['docker', 'ps', '-aq', '--filter', 'label=genai.sandbox=true'],
            capture_output=True, text=True, timeout=10, check=True,
        )
        if result.stdout.strip():
            raise AssertionError('Sandbox container(s) were not cleaned up: ' + result.stdout)


if __name__ == '__main__':
    unittest.main()
