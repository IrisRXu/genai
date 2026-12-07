"""Snapshot integrity, ablation isolation, retrieval budgets and planner integration."""
import json
from pathlib import Path
import tempfile
import unittest

from agents.memory import MemoryStore, publish_snapshot, sha256, encoded
from agents.react import ReactAgent
from core.schemas import ExecutionResult
from scripts.build_dabstep_memory import seed_records
from tests.test_react import FakeModel, FakeSandbox, execute, final
from tests.test_planner import plan, message

SOURCES = {'manual.md': sha256(b'manual')}


def record(key='rule.range', kind='rule', body='Use numeric comparison, not string equality.'):
    return {'id': key, 'kind': kind, 'description': 'Numeric range comparison',
            'tags': ['range', 'capture_delay'], 'applicability': 'Numeric capture delays only',
            'body': body, 'sources': [{'name': 'manual.md', 'sha256': SOURCES['manual.md'], 'locator': 'Section 5'}],
            'checks': ['Source reviewed'], 'dependencies': [], 'development_ids': [], 'status': 'verified'}


def action(kind, **payload):
    return json.dumps({'action': kind, **payload})


class MemoryFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def publish(self, records=None):
        return publish_snapshot(self.root, records or [record()], source_hashes=SOURCES,
                                development_ids=[], builder={'version': 'test'})


class SnapshotTests(MemoryFixture):
    def test_integrity_idempotency_and_version_mismatch(self):
        path = self.publish()
        self.assertEqual(path, self.publish())
        store = MemoryStore(path, expected_sources=SOURCES)
        self.assertEqual(store.fetch(['rule.range'])['records'][0]['body'], record()['body'])
        with self.assertRaisesRegex(ValueError, 'current dataset'):
            MemoryStore(path, expected_sources={'manual.md': sha256(b'changed')})
        rows = json.loads((path / 'records.json').read_text())
        rows[0]['body'] = 'tampered'
        (path / 'records.json').write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, 'checksum'):
            MemoryStore(path, expected_sources=SOURCES)
        # An already-loaded runtime snapshot cannot change with disk edits.
        self.assertEqual(store.fetch(['rule.range'])['records'][0]['body'], record()['body'])

    def test_manifest_tampering_and_detached_outputs(self):
        path = self.publish()
        store = MemoryStore(path, expected_sources=SOURCES)
        fetched = store.fetch(['rule.range'])
        fetched['records'][0]['body'] = 'mutated'
        self.assertNotEqual(store.fetch(['rule.range'])['records'][0]['body'], 'mutated')
        manifest = json.loads((path / 'manifest.json').read_text())
        manifest['builder']['version'] = 'mutated'
        (path / 'manifest.json').write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'checksum'):
            MemoryStore(path, expected_sources=SOURCES)

    def test_filtered_everywhere_including_direct_fetch_and_dependencies(self):
        helper = record('helper.secret', 'helper', 'SECRET_BODY')
        rule = record()
        rule['dependencies'] = ['helper.secret']
        path = self.publish([rule, helper])
        store = MemoryStore(path, expected_sources=SOURCES, allowed_kinds=['rule'])
        for result in (store.index(), store.search('range'), store.fetch(['rule.range'])):
            self.assertNotIn('helper.secret', json.dumps(result))
            self.assertNotIn('SECRET_BODY', json.dumps(result))
        with self.assertRaises(ValueError):
            store.fetch(['helper.secret'])
        with self.assertRaises(ValueError):
            store.fetch(['../../manifest.json'])

    def test_validation_rejects_candidates_unknown_sources_and_development_leakage(self):
        for field, value in [('status', 'candidate'), ('development_ids', ['heldout']),
                             ('checks', []), ('dependencies', ['missing']), ('id', '../escape')]:
            row = record()
            row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.publish([row])
        row = record()
        row['sources'][0]['sha256'] = sha256(b'wrong')
        with self.assertRaises(ValueError):
            self.publish([row])
        row = record()
        row['dependencies'] = [row['id']]
        with self.assertRaisesRegex(ValueError, 'Cyclic'):
            self.publish([row])
        with self.assertRaisesRegex(ValueError, 'unique'):
            self.publish([record(), record()])

    def test_bounds_omit_whole_records_stable_search_and_limits(self):
        rows = [record('rule.b'), record('rule.a'), record('rule.large', body='x' * 3000)]
        store = MemoryStore(self.publish(rows), expected_sources=SOURCES,
                            index_bytes=700, response_bytes=1000, fetch_limit=2)
        self.assertLessEqual(len(encoded(store.index())), 700)
        result = store.fetch(['rule.large', 'rule.a'])
        self.assertLessEqual(len(encoded(result)), 1000)
        self.assertEqual(result['omitted'], 1)
        self.assertEqual(result['records'][0]['id'], 'rule.a')
        self.assertEqual(store.search('range'), store.search('range'))
        self.assertEqual(store.search('unrelated')['records'], [])
        for ids in [[], ['rule.a'] * 2, ['rule.a', 'rule.b', 'rule.large']]:
            with self.assertRaises(ValueError):
                store.fetch(ids)
        for query in ['', 'x' * 1001, None]:
            with self.assertRaises(ValueError):
                store.search(query)

    def test_prefetch_uses_question_not_full_manual_and_honors_ablations(self):
        rule = record()
        helper = record('helper.range', 'helper', 'TESTED_HELPER_SOURCE')
        path = self.publish([rule, helper])
        store = MemoryStore(path, expected_sources=SOURCES, allowed_kinds=['rule'])
        query, result = store.prefetch('Question:\nUnrelated topic\n\nAvailable read-only files and metadata:\nrange capture_delay')
        self.assertNotIn('capture_delay', query)
        self.assertEqual(result['records'], [])
        _, result = store.prefetch('Question:\nCompare capture delays against ranges')
        self.assertEqual([r['id'] for r in result['records']], ['rule.range'])
        self.assertIn('body', result['records'][0])
        self.assertNotIn('TESTED_HELPER_SOURCE', json.dumps(result))
        disabled = MemoryStore(path, expected_sources=SOURCES, auto_retrieve=False)
        self.assertEqual(disabled.prefetch('range')[1]['records'], [])

    def test_prefetch_has_independent_record_and_byte_bounds(self):
        rows = [record('rule.a'), record('rule.b'), record('rule.c')]
        store = MemoryStore(self.publish(rows), expected_sources=SOURCES, auto_limit=2, auto_bytes=1000)
        _, result = store.prefetch('range')
        self.assertLessEqual(len(result['records']), 2)
        self.assertLessEqual(len(encoded(result)), 1000)
        self.assertEqual(result, store.prefetch('range')[1])


class MemoryLoopTests(MemoryFixture):
    def agent(self, responses, *, planning=False, calls=6, store=None):
        model = FakeModel(responses)
        sandbox = FakeSandbox([ExecutionResult(stdout='@mean[1]', exit_code=0)] * 3)
        store = store or MemoryStore(self.publish(), expected_sources=SOURCES)
        agent = ReactAgent(model, sandbox,
                           {'react': {'max_llm_calls': calls, 'max_execution_calls': 5},
                            'execution_timeout_seconds': 30},
                           memory_enabled=True, memory_store=store, planning_enabled=planning)
        return agent, model, sandbox

    def test_retrieve_then_execute_counts_model_calls_not_executions(self):
        agent, model, sandbox = self.agent([
            action('memory_search', query='range'), action('memory_fetch', ids=['rule.range']),
            execute(), final()])
        result = agent.run('task', [])
        self.assertEqual((result.status, result.llm_calls, result.execution_calls), ('completed', 4, 1))
        self.assertEqual(result.usage.total_tokens, 60)
        self.assertEqual(len(sandbox.requests), 1)
        self.assertIn(record()['body'], str(model.requests[2]))
        self.assertEqual([e.data['operation'] for e in result.trace if e.kind == 'memory'],
                         ['index', 'prefetch', 'memory_search', 'memory_fetch'])

    def test_retrieval_composes_with_planner_and_is_not_execution_evidence(self):
        agent, model, _ = self.agent([
            action('memory_fetch', ids=['rule.range']),
            message('execute', plan(), 'print(1)'),
            message('final', plan('done', [1]), '@mean[1]'),  # retrieval cannot prove completion
            message('final', plan('done', [2]), '@mean[1]')], planning=True)
        result = agent.run('task', [])
        self.assertEqual(result.status, 'completed')
        self.assertEqual(result.llm_calls, 4)
        self.assertEqual(len([e for e in result.trace if e.kind == 'plan']), 2)
        variants = model.requests[0][1]['anyOf']
        for variant in variants:
            if variant['properties']['action']['enum'][0].startswith('memory_'):
                self.assertNotIn('plan', variant['required'])
            else:
                self.assertIn('plan', variant['required'])

    def test_final_only_rejects_retrieval(self):
        agent, model, sandbox = self.agent([execute(), action('memory_fetch', ids=['rule.range'])], calls=2)
        result = agent.run('task', [])
        self.assertEqual(result.status, 'invalid_action')
        self.assertEqual(len(sandbox.requests), 1)
        self.assertEqual(model.requests[-1][1]['properties']['action']['enum'], ['final'])

    def test_retrieval_exhaustion_cannot_finish_without_execution(self):
        agent, _, sandbox = self.agent([action('memory_search', query='range')] * 5)
        result = agent.run('task', [])
        self.assertEqual((result.status, result.llm_calls, result.execution_calls), ('budget_exhausted', 5, 0))
        self.assertEqual(sandbox.requests, [])

    def test_invalid_access_is_feedback_and_reset_is_per_run(self):
        agent, model, _ = self.agent([
            action('memory_fetch', ids=['disabled']), execute(), final(), execute(), final()])
        self.assertEqual(agent.run('FIRST_TASK', []).status, 'completed')
        self.assertIn('Unknown or disabled', str(model.requests[1]))
        self.assertEqual(agent.run('SECOND_TASK', []).status, 'completed')
        self.assertNotIn('FIRST_TASK', str(model.requests[3]))
        self.assertNotIn('Unknown or disabled', str(model.requests[3]))

    def test_disabled_behavior_and_store_mismatch(self):
        config = {'react': {'max_llm_calls': 6, 'max_execution_calls': 5}, 'execution_timeout_seconds': 30}
        model = FakeModel([action('memory_fetch', ids=['rule.range']), execute(), final()])
        sandbox = FakeSandbox([ExecutionResult(stdout='@mean[1]', exit_code=0)])
        agent = ReactAgent(model, sandbox, config)
        result = agent.run('task', [])
        self.assertEqual(result.status, 'completed')
        self.assertFalse(any(e.kind == 'memory' for e in result.trace))
        self.assertNotIn('memory_fetch', json.dumps(model.requests[0][1]))
        with self.assertRaises(ValueError):
            ReactAgent(model, sandbox, config, memory_store=MemoryStore(self.publish(), expected_sources=SOURCES))

    def test_prefetch_delivers_full_body_without_a_model_lookup(self):
        agent, model, _ = self.agent([execute(), final()])
        result = agent.run('Compare capture_delay ranges', [])
        self.assertEqual(result.llm_calls, 2)
        self.assertIn(record()['body'], str(model.requests[0][0]))
        self.assertEqual([e.data['operation'] for e in result.trace if e.kind == 'memory'],
                         ['index', 'prefetch'])


class SeedTests(unittest.TestCase):
    def test_extracts_only_supported_quotes_and_preserves_ambiguity(self):
        manual = Path('data/dabstep/context/manual.md')
        if not manual.exists():
            self.skipTest('Pinned context not installed')
        rows = seed_records(manual.read_text(), sha256(manual.read_bytes()))
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r['development_ids'] == [] for r in rows))
        null_rule = next(r for r in rows if r['id'] == 'rule.null-wildcard')
        self.assertIn('discussions/2', null_rule['body'])
        with self.assertRaises(ValueError):
            seed_records('Unrecognized source version', sha256(b'unknown'))


if __name__ == '__main__':
    unittest.main()
