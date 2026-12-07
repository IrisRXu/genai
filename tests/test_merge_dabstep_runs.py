import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from core.schemas import AgentResult, ExecutionResult, TokenUsage, TraceEvent
from evaluation.dabstep_dataset import ROOT as DATA
from scripts.merge_dabstep_runs import digest, merge_runs


class MergeDABStepTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def source(self, name, task_id='5', answer='NL', model='test-model'):
        directory = self.root / name
        directory.mkdir()
        packet = 'Question ' + task_id
        manifest = {
            'benchmark': 'DABstep', 'split': 'dev', 'task_ids': [task_id],
            'run_order': [[task_id, 'A1']], 'task_packets': {task_id: packet},
            'config': {'model': model}, 'image_id': 'sha256:test', 'dataset_revision': 'test-revision',
            'scorer_provenance': {'revision': 'test-scorer'}, 'context_hashes': {},
            'harness_sha256': {'fake.py': 'snapshot'}, 'system_instructions': {'A1': 'test'},
            'manifest_sha256': 'snapshot', 'tasks_sha256': digest(DATA / 'tasks/dev.jsonl'),
            'labels_sha256': digest(DATA / 'labels/dev.jsonl'),
        }
        (directory / 'run_manifest.json').write_text(json.dumps(manifest))
        result = AgentResult(
            status='completed', answer=answer, llm_calls=1, execution_calls=1,
            usage=TokenUsage(10, 5, None, 15), trace=[
                TraceEvent(1, 'model', '2026-12-07T00:00:00Z', {'text': '{"action":"execute","code":"print(1)"}'}),
                TraceEvent(2, 'execution', '2026-12-07T00:00:01Z', ExecutionResult(stdout=answer, exit_code=0).__dict__),
            ],
        )
        artifact = {'task_id': task_id, 'architecture': 'A1',
                    'task_packet_sha256': hashlib.sha256(packet.encode()).hexdigest(),
                    'result': result.to_dict()}
        (directory / f'A1-q{task_id}.json').write_text(json.dumps(artifact))
        return directory

    def test_merge_preserves_attempts_and_extracts_process(self):
        first = self.source('first')
        second = self.source('second', '49', 'B. BE')
        output = self.root / 'combined'
        report = merge_runs([first, second], output)
        self.assertEqual(report['summary']['A1']['correct'], 2)
        self.assertEqual(report['summary']['A1']['model_calls'], 2)
        self.assertEqual(report['model_calls_during_merge'], 0)
        self.assertEqual(digest(first / 'A1-q5.json'), digest(output / 'A1-q5.json'))
        self.assertEqual(digest(second / 'A1-q49.json'), digest(output / 'A1-q49.json'))
        self.assertTrue((output / 'code/A1-q5-step1.py').exists())
        self.assertEqual((output / 'inputs/q5.txt').read_text(), 'Question 5')

    def test_duplicate_attempts_are_rejected_before_writing(self):
        first, second = self.source('first'), self.source('second')
        output = self.root / 'combined'
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            merge_runs([first, second], output)
        self.assertFalse(output.exists())

    def test_different_model_is_rejected_before_writing(self):
        first = self.source('first')
        second = self.source('second', '49', 'B. BE', model='other-model')
        output = self.root / 'combined'
        with self.assertRaisesRegex(ValueError, 'config'):
            merge_runs([first, second], output)
        self.assertFalse(output.exists())

    def test_tampered_input_is_rejected(self):
        first = self.source('first')
        path = first / 'A1-q5.json'
        artifact = json.loads(path.read_text())
        artifact['task_packet_sha256'] = 'wrong'
        path.write_text(json.dumps(artifact))
        with self.assertRaisesRegex(ValueError, 'input differs'):
            merge_runs([first], self.root / 'combined')


if __name__ == '__main__':
    unittest.main()
