"""Reusable numeric predicates. Copy this source into the sandbox script.

Actual values use base units: EUR, days, or FRACTIONAL fraud ratio (0.075 for
7.5%). k/m/% suffixes in rules are scaled to those base units. Hyphen ranges
require an explicit endpoints=(lower_inclusive, upper_inclusive) choice; this
helper does not resolve the manual's ambiguous endpoint semantics. None rules
are wildcards. Numeric predicates reject empty lists, NaN and unknown syntax.
"""
from decimal import Decimal, InvalidOperation
import re

_NUMBER = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
_ATOM = _NUMBER + r'\s*[%kKmM]?'


def _actual_number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('Actual value must be a finite number, not bool/null')
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError('Actual value must be numeric in base units') from None
    if not number.is_finite():
        raise ValueError('Actual value must be finite')
    return number


def parse_scaled_number(text):
    """Convert 100k, 1m and 7.2% to Decimal base-unit values."""
    if not isinstance(text, str):
        raise ValueError('Rule bound must be a string')
    match = re.fullmatch(r'\s*(' + _NUMBER + r')\s*([%kKmM]?)\s*', text)
    if not match:
        raise ValueError(f'Unsupported numeric bound: {text!r}')
    number = Decimal(match[1])
    scale = {'': '1', 'k': '1000', 'm': '1000000', '%': '0.01'}[match[2].lower()]
    return number * Decimal(scale)


def matches_numeric_range(value, rule, *, endpoints=None):
    """Match comparisons, explicit intervals or exact numeric values.

    Examples: matches_numeric_range(0.075, '7.2%-7.7%', endpoints=(True, False));
    matches_numeric_range(150000, '100k-1m', endpoints=(True, False));
    matches_numeric_range(1, '<3'). Unsupported syntax raises ValueError.
    """
    if rule is None:
        return True  # Documented null rule wildcard, even for a missing actual.
    if not isinstance(rule, str) or not rule.strip():
        raise ValueError('Rule must be nonempty text or None; empty lists are unresolved')
    actual = _actual_number(value)
    rule = rule.strip()
    comparison = re.fullmatch(r'(<=|>=|<|>)\s*(' + _ATOM + r')', rule)
    if comparison:
        limit = parse_scaled_number(comparison[2])
        return {'<': actual < limit, '<=': actual <= limit,
                '>': actual > limit, '>=': actual >= limit}[comparison[1]]
    interval = re.fullmatch(r'(' + _ATOM + r')\s*-\s*(' + _ATOM + r')', rule)
    if interval:
        if (not isinstance(endpoints, (tuple, list)) or len(endpoints) != 2
                or any(type(item) is not bool for item in endpoints)):
            raise ValueError('Specify endpoints=(lower_inclusive, upper_inclusive) explicitly')
        low_text, high_text = interval[1].strip(), interval[2].strip()
        if low_text.endswith('%') != high_text.endswith('%'):
            raise ValueError('Both interval bounds must consistently use percent units')
        low, high = parse_scaled_number(low_text), parse_scaled_number(high_text)
        if low > high:
            raise ValueError('Interval lower bound exceeds upper bound')
        return (actual >= low if endpoints[0] else actual > low) and (
            actual <= high if endpoints[1] else actual < high)
    return actual == parse_scaled_number(rule)


def matches_capture_delay(value, rule, *, endpoints=None):
    """Keep immediate/manual as literal categories, never invented numeric days."""
    if rule is None:
        return True
    if isinstance(rule, str) and rule in ('immediate', 'manual'):
        return value == rule
    if isinstance(value, str) and value in ('immediate', 'manual'):
        # Validate the numeric rule even though a literal category cannot match it.
        matches_numeric_range(0, rule, endpoints=endpoints)
        return False
    return matches_numeric_range(value, rule, endpoints=endpoints)


def matches_fee_list(value, rule, field):
    """Match a DABstep account type, MCC or ACI rule field."""
    types = {'account_type': str, 'merchant_category_code': int, 'aci': str}
    if field not in types:
        raise ValueError(f'Unsupported fee list field: {field!r}')
    if rule is None:
        return True
    expected_type = types[field]
    if not isinstance(rule, list) or any(type(item) is not expected_type for item in rule):
        raise ValueError(f'Malformed fee list for {field}')
    return not rule or (type(value) is expected_type and value in rule)
