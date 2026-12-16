"""CSV edge cases and type precedence after streaming optimization."""
import json
from pathlib import Path
import tempfile
import unittest

from core.dataset_metadata import csv_metadata


class MetadataTests(unittest.TestCase):
    def metadata(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input.csv'
            path.write_text(text, encoding='utf-8')
            return json.loads(csv_metadata(path))

    def test_type_precedence_samples_and_count(self):
        result = self.metadata('a,b,c,d\ntext,1,2,\n3,2.5,4,\n' + '4,3,5,\n' * 8)
        self.assertEqual(result['column_type_guesses'], ['text', 'number', 'integer', 'unknown'])
        self.assertEqual(result['row_count'], 10)
        self.assertEqual(len(result['first_five_rows']), 5)
        self.assertEqual(result['first_five_rows'][0], ['text', '1', '2', ''])

    def test_empty_and_malformed_csv(self):
        for text in ('', '\n', 'a,b\n1\n'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.metadata(text)

    def test_bom_header_only_and_blank_lines(self):
        result = self.metadata('\ufeffa,b\n\n')
        self.assertEqual(result['column_names'], ['a', 'b'])
        self.assertEqual(result['row_count'], 0)
        self.assertEqual(result['column_type_guesses'], ['unknown', 'unknown'])
