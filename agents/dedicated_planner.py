"""Structured upfront planning for data manipulation tasks."""
import json

VERSION = 'dedicated-planner-v1'
INSTRUCTIONS = """Design the computation for this data analysis question.
Use the supplied schemas and business rules. Specify the sources and columns,
join keys and expected grain, filters and wildcard semantics, aggregation and
denominator, answer units and formatting, and checks using actual data (such as
row counts and subtotals). State assumptions and how to resolve uncertainty.
Use short lists. Omit inapplicable items. Do not write code or guess the answer.
"""
FIELDS = ('sources', 'joins', 'filters', 'aggregation', 'answer_format', 'checks')
SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': list(FIELDS),
    'properties': {field: {'type': 'array', 'maxItems': 6, 'items': {'type': 'string'}}
                   for field in FIELDS},
}


def parse_plan(text):
    plan = json.loads(text)
    if not isinstance(plan, dict) or set(plan) != set(FIELDS):
        raise ValueError('Planner returned unexpected fields')
    for field, items in plan.items():
        if (not isinstance(items, list) or len(items) > 6
                or any(not isinstance(item, str) or not item.strip() or len(item) > 600 for item in items)):
            raise ValueError(f'Invalid planner field: {field}')
    if any(not plan[field] for field in ('sources', 'answer_format', 'checks')):
        raise ValueError('Planner omitted sources, output format or checks')
    return plan
