"""Regression checks for the offline report, including clean clones."""
import csv
import unittest

from scripts import reproduce as report


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.attempts = report.json_lines(report.INPUTS / 'dev_predictions.jsonl')

    def check_table(self, name, rows):
        with (report.REPORTS / name).open() as f:
            expected = list(csv.DictReader(f))
        self.assertEqual([{k: str(v) for k, v in row.items()} for row in rows], expected)

    def test_public_predictions_rescore(self):
        rows = list(report.development(self.attempts))
        self.assertEqual([r['correct'] for r in rows], [3, 3, 4, 1, 2, 3, 2, 4, 8])
        self.check_table('dabstep_development_comparison.csv', rows)

    def test_invalid_attempt_sets(self):
        for attempts in (self.attempts[1:], self.attempts + self.attempts[:1]):
            with self.assertRaises(ValueError):
                list(report.development(attempts))

    def test_weighted_accuracy(self):
        rows = list(report.benchmark())
        self.assertEqual([r['correct'] for r in rows], [113, 162, 145, 274])
        self.assertEqual(rows[-1]['overall_percent'], '60.89')
        self.check_table('dabstep_full_comparison.csv', rows)

    def test_impossible_or_ambiguous_percentage(self):
        for total in (3, 50000):
            with self.assertRaises(ValueError):
                report.recover_count('50.00', total)
