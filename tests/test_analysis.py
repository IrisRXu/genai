"""Portable report analysis, including corrupted and incomplete experiments."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from scripts.analyze_report import summarize

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'reports/dabstep_a1_dev10_20261207.json'


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_text())

    def test_committed_results_and_cli(self):
        row = summarize(self.report)[0]
        self.assertEqual((row['correct'], row['total'], row['total_tokens']), (3, 10, 88584))
        result = subprocess.run([sys.executable, '-m', 'scripts.analyze_report', str(REPORT)],
                                cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertIn('A1,3,10,0.3,10,10,10,88584,1.0', result.stdout)

    def test_missing_usage_is_unknown(self):
        self.report['scores'][0]['usage']['total_tokens'] = None
        row = summarize(self.report)[0]
        self.assertIsNone(row['total_tokens'])
        self.assertEqual(row['token_coverage'], 0.9)

    def test_duplicates_and_missing_attempts_are_errors(self):
        for change in ('duplicate', 'missing'):
            report = copy.deepcopy(self.report)
            if change == 'duplicate':
                report['scores'].append(report['scores'][0])
            else:
                report['scores'].pop()
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize(report)

    def test_invalid_metrics_rejected(self):
        for field, value in [('llm_calls', -1), ('latency_seconds', float('nan')),
                             ('execution_calls', True), ('correct', 'false')]:
            report = copy.deepcopy(self.report)
            report['scores'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize(report)

    def test_mismatched_architecture_tasks_rejected(self):
        extra = copy.deepcopy(self.report['scores'][0])
        extra['architecture'] = 'A2'
        self.report['scores'].append(extra)
        self.report['summary']['A2'] = {'total': 1, 'correct': 1}
        with self.assertRaisesRegex(ValueError, 'task sets differ'):
            summarize(self.report)

    def test_bad_cli_input_has_actionable_error(self):
        result = subprocess.run([sys.executable, '-m', 'scripts.analyze_report', 'missing.json'],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('missing.json', result.stderr)
        self.assertNotIn('Traceback', result.stderr)
