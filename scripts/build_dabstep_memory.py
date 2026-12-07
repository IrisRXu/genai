"""Publish a source-only seed snapshot; no task/label reads or model calls.

This deterministic builder extracts exact manual statements, not learned lessons.
It validates quotations against pinned source bytes, not the truth of the manual.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from agents.memory import publish_snapshot
from evaluation.dabstep_dataset import ROOT as DATA, prepare_context

BUILDER_VERSION = 'dabstep-manual-seed-v1'


def seed_records(manual, source_hash):
    def quote_line(prefix):
        matches = [line for line in manual.splitlines() if line.startswith(prefix)]
        if len(matches) != 1:
            raise ValueError(f'Expected exactly one source statement: {prefix}')
        return matches[0]

    definitions = [
        ('capture-delay', 'Capture delay numeric ranges versus literal categories',
         ['capture_delay', 'range', 'immediate', 'manual'],
         ['* **capture_delay**:'],
         'Interpret numeric days against the documented ranges, rather than comparing unequal strings. '
         'The text says between for 3-5 but does not explicitly define endpoint inclusion. '
         'Do not map immediate/manual to a number without further source support.'),
        ('monthly-volume', 'Natural-month merchant volume and volume range units',
         ['monthly_volume', 'month', 'volume', '100k', '1m'],
         ['* **monthly_volume**:', '* Monthly volumes and rates'],
         'Use calendar months, not rolling 30-day windows. The k/m examples specify scale. '
         'The manual does not explicitly settle every interval endpoint.'),
        ('fee-formula', 'Transaction fee formula and rate scaling',
         ['fee', 'fixed_amount', 'rate', 'transaction_value', '10000'],
         ['* The fee then', '* Fixed amount and transaction values'],
         'Apply only after selecting the applicable fee rule; this formula does not define '
         'which rules match or how to aggregate fees for the question.'),
        ('null-wildcard', 'Null fee-rule fields apply to all values; empty lists are unresolved',
         ['null', 'wildcard', 'aci', 'merchant_category_code', 'empty', 'list'],
         ['* If a field is set to null'],
         'This statement explicitly covers null. It does not explicitly assign the same '
         'meaning to an empty list; do not treat empty-list behavior as verified from this statement.'),
        ('fraud-definition', 'Fraud volume ratio definition and inconsistent wording',
         ['fraud', 'monthly_fraud_level', 'ratio', 'percent', 'volume'],
         ['* **monthly_fraud_level**:', 'Fraud is defined as'],
         'Section 7 explicitly defines fraudulent volume / total volume. Section 5 wording '
         'orders the quantities differently; retain this ambiguity when checking calculations. '
         'Convert consistently between fractional ratios and percent-formatted rules.'),
        ('domestic-transaction', 'Intracountry means issuer country equals acquiring country',
         ['intracountry', 'issuer', 'acquirer', 'country', 'domestic'],
         ['* **intracountry**:'],
         'This rule concerns the issuer and acquirer countries, not simply the merchant country.'),
    ]
    records = []
    for key, description, tags, prefixes, interpretation in definitions:
        quotes = [quote_line(prefix) for prefix in prefixes]
        records.append({
            'id': 'rule.' + key, 'kind': 'rule', 'description': description, 'tags': tags,
            'applicability': 'DABstep payment rules for the pinned manual; inspect original sources for unresolved cases.',
            'body': 'Exact source statements:\n' + '\n'.join(quotes) + '\n\nInterpretation and limits:\n' + interpretation,
            'sources': [{'name': 'manual.md', 'sha256': source_hash,
                         'locator': 'Sections 5 and 7' if key == 'fraud-definition' else 'Section 5'}],
            'checks': ['Quoted statements occur exactly once in the pinned manual.',
                       'Interpretation is hand-authored; no task accuracy or helper execution validation claimed.'],
            'dependencies': [], 'development_ids': [], 'status': 'verified',
        })
    return records


def build(root=DATA, output=Path('memory/snapshots')):
    files, _, _ = prepare_context(root)  # source files only; checks pinned bytes
    sources = {Path(path).name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in files}
    manual = (root / 'context/manual.md').read_text()
    records = seed_records(manual, sources['manual.md'])
    return publish_snapshot(output, records, source_hashes=sources, development_ids=[],
                            builder={'version': BUILDER_VERSION,
                                     'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                     'mode': 'source-only deterministic extraction with hand-authored interpretations',
                                     'model': None, 'model_calls': 0})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root', type=Path, default=Path('memory/snapshots'))
    args = parser.parse_args()
    path = build(output=args.output_root)
    print(json.dumps({'snapshot': str(path.resolve()), 'record_count': 6, 'model_calls': 0}, indent=2))


if __name__ == '__main__':
    main()
