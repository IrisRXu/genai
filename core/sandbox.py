"""Fresh Docker container per execution. Generated Python never runs on host."""
from __future__ import annotations

import codecs
import json
import math
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Protocol

from core.schemas import ExecutionResult

ROOT = Path(__file__).resolve().parents[1]


class Sandbox(Protocol):
    def execute(self, code: str, task_files: list[str],
                timeout_seconds: float) -> ExecutionResult: ...


class _BoundedOutput:
    """Continuously drain a pipe but retain only a fixed character prefix."""

    def __init__(self, limit: int):
        self.limit = limit
        self.text = ''
        self.truncated = False

    def drain(self, pipe):
        decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        try:
            while chunk := pipe.read(4096):
                self._append(decoder.decode(chunk))
            self._append(decoder.decode(b'', final=True))
        finally:
            pipe.close()

    def _append(self, text):
        remaining = self.limit - len(self.text)
        self.truncated |= len(text) > remaining
        self.text += text[:remaining]

    def render(self):
        # The explicit marker is additional to the configured retained prefix.
        return self.text + ('\n[output truncated]' if self.truncated else '')


class DockerSandbox:
    def __init__(self, config_path: str | Path = ROOT / 'config.json',
                 allowed_root: str | Path = ROOT / 'data/dabench/da-dev-tables',
                 *, allowed_extensions: tuple[str, ...] = ('.csv',),
                 allowed_files: list[str] | None = None):
        self.config = json.loads(Path(config_path).read_text())['sandbox']
        self.allowed_root = Path(allowed_root).resolve(strict=True)
        self.allowed_extensions = frozenset(allowed_extensions)
        if not self.allowed_extensions or not self.allowed_extensions <= {'.csv', '.json', '.md'}:
            raise ValueError('Only CSV, JSON and Markdown extensions are supported')
        if self.allowed_extensions != {'.csv'} and allowed_files is None:
            raise ValueError('Non-CSV context requires an explicit file allowlist')
        self.allowed_files = (frozenset(Path(p).resolve(strict=True) for p in allowed_files)
                              if allowed_files is not None else None)
        if self.allowed_files is not None:
            for path in self.allowed_files:
                if not path.is_relative_to(self.allowed_root) or not path.is_file() or path.suffix.lower() not in self.allowed_extensions:
                    raise ValueError('Allowlisted files must be supported files under the approved root')
        for key in ('memory_mb', 'pids_limit', 'tmpfs_size_mb', 'output_limit_chars'):
            value = self.config[key]
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f'{key} must be a positive integer')
        for key in ('cpus', 'startup_timeout_seconds', 'cleanup_timeout_seconds'):
            self._positive_seconds(self.config[key])
        if not isinstance(self.config['image'], str) or not self.config['image'].strip():
            raise ValueError('sandbox.image must be a nonempty string')
        # Resolved lazily once; all later executions use this immutable image ID.
        self.image_id: str | None = None

    @staticmethod
    def _positive_seconds(value):
        if (isinstance(value, bool) or not isinstance(value, (float, int))
                or not math.isfinite(value) or value <= 0):
            raise ValueError('Timeouts and CPU limit must be positive finite numbers')

    def _files(self, task_files):
        files, names = [], set()
        for value in task_files:
            path = Path(value).resolve(strict=True)
            if not path.is_relative_to(self.allowed_root) or not path.is_file() or path.suffix.lower() not in self.allowed_extensions:
                raise ValueError(f'Only supported context files under {self.allowed_root} are approved')
            if self.allowed_files is not None and path not in self.allowed_files:
                raise ValueError('File is not in the explicit context allowlist')
            if path.name in names or any(c in str(path) for c in (',', '\n', '\r')):
                raise ValueError('Duplicate file names or unsupported mount path')
            names.add(path.name)
            files.append(path)
        return files

    def _control(self, *args, timeout=None):
        result = subprocess.run(
            ['docker', *args], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=timeout or self.config['startup_timeout_seconds'],
        )
        if result.returncode:
            raise RuntimeError(f'docker {args[0]} failed: {result.stderr.strip()}')
        return result.stdout.strip()

    def _create_args(self, name, script, files):
        c = self.config
        args = [
            'create', '--name', name, '--pull=never',
            '--network=none', '--read-only', '--user=10001:10001',
            '--cap-drop=ALL', '--security-opt=no-new-privileges',
            '--memory', f'{c["memory_mb"]}m',
            '--memory-swap', f'{c["memory_mb"]}m',
            '--cpus', str(c['cpus']), '--pids-limit', str(c['pids_limit']),
            '--ulimit', 'nofile=256:256', '--ulimit', 'core=0:0',
            '--tmpfs', f'/tmp:rw,noexec,nosuid,nodev,size={c["tmpfs_size_mb"]}m,mode=1777',
            '--workdir=/tmp', '--init', '--restart=no', '--log-driver=none',
            '--no-healthcheck', '--label=genai.sandbox=true',
            '--mount', f'type=bind,src={script},dst=/runner/task.py,readonly',
        ]
        for path in files:
            args.extend(['--mount', f'type=bind,src={path},dst=/data/{path.name},readonly'])
        args.append(self.image_id)
        return args

    def execute(self, code: str, task_files: list[str],
                timeout_seconds: float) -> ExecutionResult:
        """Return bounded observations, including all startup/cleanup time.

        timeout_seconds covers container start plus Python execution. Image
        inspection, create, inspect and cleanup have separate bounded deadlines.
        An image must be built explicitly; execution never pulls or falls back.
        """
        started = time.perf_counter()
        stdout = _BoundedOutput(self.config['output_limit_chars'])
        stderr = _BoundedOutput(self.config['output_limit_chars'])
        name = 'genai-exec-' + uuid.uuid4().hex
        process, threads = None, []
        attempted_create = False
        timed_out, exit_code, error = False, None, None
        with tempfile.TemporaryDirectory(prefix='genai-code-') as directory:
            try:
                self._positive_seconds(timeout_seconds)
                if not isinstance(code, str) or not code.strip():
                    raise ValueError('code must be a nonempty string')
                files = self._files(task_files)
                if self.image_id is None:
                    self.image_id = self._control('image', 'inspect', self.config['image'], '--format', '{{.Id}}')
                script = Path(directory) / 'task.py'
                script.write_text(code, encoding='utf-8')
                # Only this file is mounted. The private host temp dir remains unmounted.
                script.chmod(0o444)
                attempted_create = True
                self._control(*self._create_args(name, script, files))
                process = subprocess.Popen(
                    ['docker', 'start', '--attach', name], stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                for output, pipe in ((stdout, process.stdout), (stderr, process.stderr)):
                    thread = threading.Thread(target=output.drain, args=(pipe,), daemon=True)
                    thread.start()
                    threads.append(thread)
                try:
                    process.wait(timeout=timeout_seconds)
                except subprocess.TimeoutExpired:
                    timed_out = True
                if not timed_out:
                    state = json.loads(self._control('inspect', '--format', '{{json .State}}', name))
                    if state['Running']:
                        raise RuntimeError('Docker attach exited while container was still running')
                    exit_code = state['ExitCode']
                    if state.get('Error'):
                        error = f'Container startup error: {state["Error"]}'
            except Exception as exc:
                error = f'{type(exc).__name__}: {exc}'
            finally:
                if attempted_create:
                    try:
                        # This terminates the container and its children, not just docker CLI.
                        self._control('rm', '--force', name, timeout=self.config['cleanup_timeout_seconds'])
                    except Exception as exc:
                        error = f'{error + "; " if error else ""}Container cleanup failed ({name}): {exc}'
                if process is not None:
                    try:
                        process.wait(timeout=self.config['cleanup_timeout_seconds'])
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    for thread in threads:
                        thread.join(timeout=self.config['cleanup_timeout_seconds'])
                    if any(thread.is_alive() for thread in threads):
                        error = f'{error + "; " if error else ""}Docker output pipes did not close'
        return ExecutionResult(
            stdout=stdout.render(), stderr=stderr.render(), exit_code=exit_code,
            timed_out=timed_out, duration_seconds=time.perf_counter() - started,
            stdout_truncated=stdout.truncated, stderr_truncated=stderr.truncated,
            error=error,
        )
