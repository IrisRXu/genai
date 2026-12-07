"""Publication requires helper sandbox success; no generated code runs on host."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from agents.memory import MemoryStore
from core.schemas import ExecutionResult
from scripts import build_dabstep_memory as builder
from tests.test_memory import record, SOURCES


class BuilderTests(unittest.TestCase):
    def run_build(self, result, *, rules_only=False):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / 'context').mkdir()
        manual = root / 'context/manual.md'
        manual.write_text('manual')
        rules = [record('rule.' + key) for key in ('capture-delay', 'monthly-volume', 'fraud-definition', 'null-wildcard')]
        sandbox = Mock(image_id='sha256:test-image')
        sandbox.execute.return_value = result
        with (patch.object(builder, 'prepare_context', return_value=([str(manual)], '', {})),
              patch.object(builder, 'seed_records', return_value=rules),
              patch.object(builder, 'DockerSandbox', return_value=sandbox) as factory):
            if not rules_only and not result.succeeded:
                with self.assertRaisesRegex(ValueError, 'no snapshot published'):
                    builder.build(root, root / 'snapshots')
                self.assertFalse((root / 'snapshots').exists())
                return
            path = builder.build(root, root / 'snapshots', rules_only=rules_only)
            if rules_only:
                factory.assert_not_called()
                self.assertFalse(any(r['kind'] == 'helper' for r in json.loads((path / 'records.json').read_text())))
            else:
                code, files, timeout = sandbox.execute.call_args.args
                self.assertIn('def matches_numeric_range', code)
                self.assertIn('check_range_helpers()', code)
                self.assertEqual((files, timeout), ([], 30))
                store = MemoryStore(path, expected_sources=SOURCES)
                helper = store.fetch(['helper.range-predicates'])['records'][0]
                self.assertIn('def matches_capture_delay', helper['body'])
                manifest = json.loads((path / 'manifest.json').read_text())
                self.assertEqual(manifest['builder']['helper_validation']['checks_passed'], 56)

    def test_failed_helper_never_published(self):
        self.run_build(ExecutionResult(exit_code=1, stderr='boundary failed'))

    def test_validated_helper_source_and_provenance_are_published(self):
        self.run_build(ExecutionResult(exit_code=0, stdout='RANGE_HELPER_CHECKS=56\n'))

    def test_rules_only_requires_no_docker(self):
        self.run_build(None, rules_only=True)


if __name__ == '__main__':
    unittest.main()
