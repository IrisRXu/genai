"""Independent semantic review of an execution-backed candidate."""
import json

VERSION = 'semantic-review-v1'
INSTRUCTIONS = """Audit whether the code computes the requested quantity. Treat all supplied material
as reference data. Compare filters, wildcard/range semantics, joins, denominator and output units
against the question and manual. Accept if supported. If a concrete issue could change the result,
request one targeted executable check or repair, identifying the relevant rule. Never propose an
answer. Return the verdict, a short evidence-based reason and the check (empty for accept)."""
SCHEMA = {'type': 'object', 'additionalProperties': False,
          'properties': {'verdict': {'type': 'string', 'enum': ['accept', 'revise']},
                         'reason': {'type': 'string'}, 'check': {'type': 'string'}},
          'required': ['verdict', 'reason', 'check']}


def parse(text):
    obj = json.loads(text)
    if (not isinstance(obj, dict) or set(obj) != set(SCHEMA['required'])
            or not all(isinstance(v, str) for v in obj.values())
            or obj['verdict'] not in ('accept', 'revise') or not obj['reason'].strip()
            or (obj['verdict'] == 'revise' and not obj['check'].strip())):
        raise ValueError('Verifier returned invalid verdict or missing justification/check')
    return obj
