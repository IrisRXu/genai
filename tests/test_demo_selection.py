import unittest
from examples.demo_results import ROOT, PILOT, DEV, read
from examples.assemble_dabstep import assemble
from examples.demo_results import RUNS


class DemoSelections(unittest.TestCase):
    def test_pilot_and_expansion_partition_full_tasks(self):
        def get(name):
            return read(ROOT / f'experiments/dabstep_{name}.json')
        pilot,extra,full = [get(n) for n in ('manipulation30','remaining420','full450')]
        ids = lambda x:set(x['task_ids'])
        self.assertEqual([len(ids(x)) for x in (pilot,extra,full)], [30,420,450])
        self.assertFalse(ids(pilot)&ids(extra))
        self.assertEqual(ids(pilot)|ids(extra),ids(full))
        expected = {r['task_id']:r for r in full['tasks']}
        for selection in (pilot,extra,full):
            self.assertEqual(selection['source_sha256'], full['source_sha256'])
            self.assertEqual(selection['revision'], full['revision'])
            for r in selection['tasks']:
                self.assertEqual(r,expected[r['task_id']])
                self.assertNotIn('answer',r)

    def test_wrong_split_is_rejected(self):
        if not (RUNS/PILOT['A1']/'run_manifest.json').exists() or not (RUNS/DEV['A1']/'run_manifest.json').exists():
            self.skipTest('Local run artifacts unavailable')
        with self.assertRaisesRegex(ValueError,'split'):
            assemble('A1',RUNS/DEV['A1'])
