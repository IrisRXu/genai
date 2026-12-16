import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

from examples import full_a6 as run


class FullRunTests(unittest.TestCase):
    def test_disjoint_partitions(self):
        selection = run.read(run.SELECTION)
        batches = run.partition(selection)
        self.assertEqual([len(x) for x in batches], [25] * 18)
        self.assertEqual(set().union(*map(set, batches)), set(selection['task_ids']))
        selection['task_ids'][0] = selection['task_ids'][1]
        with self.assertRaises(ValueError):
            run.partition(selection)

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(run, 'OUT', self.root))
        self.enterContext(redirect_stdout(StringIO()))

    def prepare(self):
        ids = ['2', '1']
        selection = dict(task_ids=ids, tasks=[dict(task_id=i, level='hard') for i in ids])
        batches = [['1'], ['2']]
        for index, (i,) in enumerate(batches):
            folder = run.directory(index)
            folder.mkdir()
            m = dict(task_ids=[i], selection=selection, split='default', conditions={'A6':run.CONDITION},
                     image_id=run.IMAGE, memory={'snapshot_id':run.SNAPSHOT}, labels_sha256=None,
                     task_packets={i:'packet'})
            (folder/'run_manifest.json').write_text(json.dumps(m))
            r = dict(status='completed' if i=='2' else 'execution_error', answer='' if i=='2' else None,
                     llm_calls=4, execution_calls=2, usage={},
                     trace=[dict(kind='execution', step=3, data=dict(role='coder', exit_code=0,
                            stdout='DABSTEP_RESULT: {"answer": ""}')),
                            dict(kind='termination', data=dict(source='coder', execution_step=3))])
            x = dict(task_id=i, condition=run.CONDITION, architecture='A6', memory=m['memory'],
                     task_packet_sha256=hashlib.sha256(b'packet').hexdigest(), result=r)
            (folder/f'A6-q{i}.json').write_text(json.dumps(x))
        return selection, batches

    def test_preserve_native_empty_and_distinguish_failure(self):
        args = self.prepare()
        run.assemble(*args)
        run.assemble(*args)
        self.assertEqual([json.loads(x) for x in (self.root/'submission.jsonl').read_text().splitlines()],
                         [dict(task_id='2', agent_answer=''), dict(task_id='1', agent_answer='__NO_AGENT_ANSWER__')])

    def test_reject_inconsistent_evidence(self):
        args = self.prepare()
        path = run.directory(1)/'A6-q2.json'
        x = run.read(path)
        x['result']['answer'] = 'different'
        path.write_text(json.dumps(x))
        with self.assertRaises(ValueError):
            run.assemble(*args)
        self.assertFalse((self.root/'submission.jsonl').exists())
