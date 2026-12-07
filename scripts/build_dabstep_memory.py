"""Publish source rules and sandbox-tested helpers; no task/label reads or LLM calls.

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
from core.sandbox import DockerSandbox

BUILDER_VERSION = 'dabstep-procedural-seed-v3'
ASSETS = Path(__file__).resolve().parents[1] / 'memory_assets'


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
        ('null-wildcard', 'Null and empty fee-rule lists are unrestricted',
         ['null', 'wildcard', 'aci', 'merchant_category_code', 'empty', 'list'],
         ['* If a field is set to null'],
         'An Adyen maintainer clarified that empty MCC lists apply to all MCCs and extended '
         'the same logic to other empty rule attributes: https://huggingface.co/datasets/adyen/DABstep/discussions/2. '
         'For account_type, merchant_category_code and aci, skip that condition for null or []; '
         'otherwise require membership. Keep checking the other conditions.'),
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
                         'locator': ('Sections 5 and 7' if key == 'fraud-definition' else
                                     'Section 5; Adyen clarification: https://huggingface.co/datasets/adyen/DABstep/discussions/2'
                                     if key == 'null-wildcard' else 'Section 5')}],
            'checks': ['Quoted statements occur exactly once in the pinned manual.',
                       'Interpretation is hand-authored; no task accuracy or helper execution validation claimed.'],
            'dependencies': [], 'development_ids': [], 'status': 'verified',
        })
    return records


def helper_record(source, source_hash, validation):
    return {
        'id': 'helper.range-predicates', 'kind': 'helper',
        'description': 'Tested predicates for applicable fee rules: percent and volume ranges, capture delay, empty list matching',
        'tags': ['fee', 'rules', 'applicable', 'payment', 'capture_delay', 'monthly_volume',
                 'monthly_fraud_level', 'percent', 'range', 'merchant', 'aci', 'mcc', 'account_type'],
        'applicability': 'Individual range and list predicates. Actual fraud values are '
                         'fractions; interval endpoints require an explicit caller choice. Pass rule[field] to detect missing keys.',
        'body': 'Copy this complete source into each self-contained execution. '
                'Use matches_numeric_range, matches_capture_delay and matches_fee_list. '
                'This does not select applicable fee rules, choose aggregation, or verify the final answer.\n\n'
                + source,
        'sources': [{'name': 'manual.md', 'sha256': source_hash, 'locator': 'Sections 5 and 7'}],
        'checks': ['56 parsing, boundary, scale, category and invalid-input checks passed in the pinned Docker sandbox.',
                   'Helper SHA256: ' + validation['helper_sha256'],
                   'Check suite SHA256: ' + validation['checks_sha256'],
                   'Docker image: ' + validation['image_id'],
                   'Endpoint policy is caller-selected, not asserted as benchmark truth.'],
        'dependencies': ['rule.capture-delay', 'rule.monthly-volume', 'rule.fraud-definition', 'rule.null-wildcard'],
        'development_ids': [], 'status': 'verified',
    }


def build(root=DATA, output=Path('memory/snapshots'), *, rules_only=False, sandbox_image=None):
    files, _, _ = prepare_context(root)  # source files only; checks pinned bytes
    sources = {Path(path).name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in files}
    manual = (root / 'context/manual.md').read_text()
    records = seed_records(manual, sources['manual.md'])
    validation = None
    if not rules_only:
        source = (ASSETS / 'range_predicates.py').read_text()
        checks = (ASSETS / 'range_checks.py').read_text()
        sandbox = DockerSandbox(allowed_root=root / 'context',
                                allowed_extensions=('.csv', '.json', '.md'), allowed_files=files)
        if sandbox_image:
            sandbox.image_id = sandbox._control('image', 'inspect', sandbox_image, '--format', '{{.Id}}')
        result = sandbox.execute(source + '\n' + checks, [], 30)
        if (not result.succeeded or result.stdout_truncated
                or result.stdout.strip() != 'RANGE_HELPER_CHECKS=56'):
            raise ValueError('Helper validation failed; no snapshot published: '
                             + str(result.error or result.stderr or result.stdout))
        validation = {'helper_sha256': hashlib.sha256(source.encode()).hexdigest(),
                      'checks_sha256': hashlib.sha256(checks.encode()).hexdigest(),
                      'image_id': sandbox.image_id, 'checks_passed': 56}
        records.append(helper_record(source, sources['manual.md'], validation))
    return publish_snapshot(output, records, source_hashes=sources, development_ids=[],
                            builder={'version': BUILDER_VERSION,
                                     'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                     'mode': 'source-only rules and reviewed procedural helpers',
                                     'helper_validation': validation,
                                     'model': None, 'model_calls': 0})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root', type=Path, default=Path('memory/snapshots'))
    parser.add_argument('--rules-only', action='store_true', help='Omit helpers; no Docker required')
    parser.add_argument('--sandbox-image', help='Explicit sandbox image/tag override; resolved ID is recorded')
    args = parser.parse_args()
    path = build(output=args.output_root, rules_only=args.rules_only, sandbox_image=args.sandbox_image)
    print(json.dumps({'snapshot': str(path.resolve()), 'record_count': 6 if args.rules_only else 7,
                      'model_calls': 0}, indent=2))


if __name__ == '__main__':
    main()
