import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from agents.multi_agent import tool_prelude
from memory_assets import fee_tools as tools


class FeeToolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(tools, '_DATA', self.root))
        self.enterContext(redirect_stderr(io.StringIO()))
        rule = dict(ID=1, fixed_amount=0.1, rate=10, card_scheme='X', account_type=[],
                    aci=[], is_credit=None, merchant_category_code=[], intracountry=1.0,
                    capture_delay='3-5', monthly_fraud_level='5%-10%', monthly_volume='100k-1m')
        self.rules = [rule, dict(rule, ID=2, is_credit=False, aci=['A'], rate=20)]
        (self.root / 'fees.json').write_text(json.dumps(self.rules))
        merchant = dict(merchant='Shop', account_type='H', capture_delay='5', merchant_category_code=123)
        (self.root / 'merchant_data.json').write_text(json.dumps([merchant]))
        txn = dict(merchant='Shop', year=2024, day_of_year=32, eur_amount=95000, card_scheme='X',
                   is_credit=False, aci='A', issuing_country='NL', acquirer_country='NL',
                   has_fraudulent_dispute=False, is_refused_by_adyen=False)
        with (self.root / 'payments.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(txn))
            writer.writeheader()
            writer.writerows([txn, dict(txn, day_of_year=60, eur_amount=5000, has_fraudulent_dispute=True),
                              dict(txn, day_of_year=61, eur_amount=7)])

    def test_hypothetical_wildcards_and_boolean(self):
        self.assertEqual(tools.filter_fee_rules(is_credit=True, account_type='R'), self.rules[:1])
        self.assertEqual(tools.filter_fee_rules(is_credit=False), self.rules)
        self.assertEqual(tools.filter_fee_rules(intracountry=False), [])
        self.assertAlmostEqual(tools.average_fee(self.rules, 100), .25)
        with self.assertRaises(ValueError):
            tools.average_fee([], 100)
        with self.assertRaises(ValueError):
            tools.filter_fee_rules(monthly_fraud_level=7.5)

    def test_observed_month_and_scenarios(self):
        args = ('Shop', 2024, 2)
        self.assertEqual(tools.monthly_features(*args),
                         dict(count=2, volume_eur=100000, fraud_eur=5000, fraud_ratio=.05))
        base = tools.match_transaction_fees(*args)
        self.assertEqual(base[1]['fee_ids'], [1, 2])
        self.assertAlmostEqual(base[1]['mean_fee'], 7.6)
        change = tools.match_transaction_fees(*args, rates={1: 0}, fraud_aci='B')
        self.assertEqual(change[0]['fee_ids'], [1, 2])
        self.assertEqual(change[1]['fee_amounts'], {1: .1})
        self.assertEqual(tools.match_transaction_fees(*args), base)
        self.assertIsNone(tools.match_transaction_fees('Shop', 2024, 3)[0]['mean_fee'])

    def test_sandbox_namespace_and_retrieval(self):
        scope = {}
        exec(tool_prelude(), scope)
        scope['_fee_library']['_DATA'] = self.root
        self.assertIn('average_fee', scope['search_tools']('hypothetical quote'))
        self.assertEqual(scope['search_tools']('weather'), {})
        exec("math = None\nrules = filter_fee_rules(is_credit=True)\nfee = average_fee(rules, 100)", scope)
        self.assertAlmostEqual(scope['fee'], .2)
        self.assertNotIn('matches_numeric_range', scope)
