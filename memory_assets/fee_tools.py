"""DABstep fee tools. In Docker the runner embeds the pinned predicates first."""
from copy import deepcopy
import calendar
import csv
import json
import math
import sys
from functools import lru_cache, wraps
from pathlib import Path

if __package__:
    from .range_predicates import matches_capture_delay, matches_fee_list, matches_numeric_range

_DATA = Path('/data')
_CARDS = {}


def _tool(keywords):
    def decorate(func):
        _CARDS[func.__name__] = (set(keywords.split()), func.__doc__)

        @wraps(func)
        def logged(*args, **kwargs):
            if func.__name__ not in _seen:
                print('DABSTEP_TOOL:', func.__name__, file=sys.stderr)
                _seen.add(func.__name__)
            return func(*args, **kwargs)
        return logged
    return decorate


_seen = set()


def tool_names():
    return tuple(_CARDS)


def search_tools(query):
    """Return matching tool signatures and usage notes, ranked by keyword overlap."""
    import re
    terms = set(re.findall('[a-z]+', query.lower()))
    ranked = sorted(_CARDS, key=lambda k: -len(terms & _CARDS[k][0]))
    return {k: _CARDS[k][1] for k in ranked if terms & _CARDS[k][0]}


@lru_cache(maxsize=2)
def _read_json(path):
    return json.loads(path.read_text())


def _matches(field, value, rule):
    if field in ('account_type', 'merchant_category_code', 'aci'):
        return matches_fee_list(value, rule, field)
    if field == 'capture_delay':
        return matches_capture_delay(value, rule, endpoints=(True, True))
    if field in ('monthly_volume', 'monthly_fraud_level'):
        return matches_numeric_range(value, rule, endpoints=(True, True))
    return rule is None or rule == value


def _filter(fees, conditions):
    return [r for r in fees if all(_matches(k, v, r[k]) for k, v in conditions.items())]


@_tool('fee fees rules rule quote credit scheme mcc aci type account applicable charge')
def filter_fee_rules(*, card_scheme=None, account_type=None, merchant_category_code=None,
                     is_credit=None, aci=None, intracountry=None, capture_delay=None,
                     monthly_volume=None, monthly_fraud_level=None):
    """filter_fee_rules(card_scheme=str, account_type=str, merchant_category_code=int, is_credit=bool, aci=str, intracountry=bool, capture_delay=days_or_category, monthly_volume=EUR, monthly_fraud_level=fraction) -> list of fee dicts with ID. Reads fees.json. All keywords optional. Supply ONLY stated attributes. Null rules and empty list rules match all. Omitted attributes impose no constraint."""
    conditions = {k: v for k, v in locals().items() if v is not None}
    for field in ('is_credit', 'intracountry'):
        if field in conditions and type(conditions[field]) is not bool:
            raise TypeError(f'{field} requires a bool')
    if merchant_category_code is not None and type(merchant_category_code) is not int:
        raise TypeError('merchant_category_code requires an integer')
    if monthly_fraud_level is not None and not 0 <= monthly_fraud_level <= 1:
        raise ValueError('Use a fractional fraud level between 0 and 1')
    return deepcopy(_filter(_read_json(_DATA / 'fees.json'), conditions))


def _fee(r, amount, rates):
    return r['fixed_amount'] + rates.get(r['ID'], r['rate']) * amount / 10000


@_tool('fee fees quote average cost charge eur amount value rate')
def average_fee(rules, transaction_value):
    """average_fee(rules, transaction_value) -> EUR float. Unweighted mean across nonempty filter_fee_rules output at a hypothetical amount. Round only the final answer."""
    if not rules:
        raise ValueError('No matching fee rules. Check the filters before averaging.')
    return math.fsum(_fee(r, transaction_value, {}) for r in rules) / len(rules)


@lru_cache(maxsize=8)
def _month(root, merchant, year, month):
    if type(month) is not int or month not in range(1, 13):
        raise ValueError('month must be an integer 1..12')
    start = sum(calendar.monthrange(year, m)[1] for m in range(1, month))
    end = start + calendar.monthrange(year, month)[1]
    rows = []
    with (root / 'payments.csv').open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream)
        names = next(reader)
        idx = names.index('merchant')
        for values in reader:
            if values[idx] != merchant:
                continue
            row = dict(zip(names, values, strict=True))
            day = int(row['day_of_year'])
            if int(row['year']) != year or not start < day <= end:
                continue
            row.update(year=year, day_of_year=day, eur_amount=float(row['eur_amount']))
            for field in ('has_fraudulent_dispute', 'is_credit', 'is_refused_by_adyen'):
                row[field] = {'true': True, 'false': False}[row[field].lower()]
            rows.append(row)
    volume = math.fsum(t['eur_amount'] for t in rows)
    fraud = math.fsum(t['eur_amount'] for t in rows if t['has_fraudulent_dispute'])
    return rows, volume, fraud


@_tool('month monthly volume fraud fraudulent ratio dispute disputes rate merchant')
def monthly_features(merchant, year, month):
    """monthly_features(merchant, year, month) -> dict with count, volume_eur, fraud_eur, fraud_ratio (fraction or None). All merchant payments in the calendar month, month is 1..12. Does not define any penalty."""
    rows, volume, fraud = _month(_DATA, merchant, year, month)
    return dict(count=len(rows), volume_eur=volume, fraud_eur=fraud,
                fraud_ratio=fraud / volume if volume else None)


@_tool('fee fees applicable merchant transactions transaction pay delta change changed cost aci incentive')
def match_transaction_fees(merchant, year, month, *, rates=None, fraud_aci=None):
    """match_transaction_fees(merchant, year, month, rates=None, fraud_aci=None) -> list of payment dicts for an observed calendar month (integer 1..12). Reads all required files. Adds fee_ids (list of ints), fee_amounts (dict mapping each matched integer ID to EUR), mean_fee (unweighted EUR per payment or None for no match). Use {i for t in rows for i in t['fee_ids']} for IDs. Filter day_of_year after matching. Optional rates={int_ID:new_rate} in basis points. Optional fraud_aci='A' overrides ACI for disputed payments only. For a rule-specific delta compare fee_amounts for that ID, not mean_fee. Check unmatched coverage before comparing costs."""
    rows, volume, fraud = _month(_DATA, merchant, year, month)
    merchants = [r for r in _read_json(_DATA / 'merchant_data.json') if r['merchant'] == merchant]
    if len(merchants) != 1:
        raise ValueError('Expected a single merchant profile')
    if not rows:
        return []
    if volume <= 0:
        raise ValueError('Monthly fraud ratio is undefined for nonpositive volume')
    rules = _read_json(_DATA / 'fees.json')
    if rates is None:
        rates = {}
    if not isinstance(rates, dict) or set(rates) - {r['ID'] for r in rules}:
        raise ValueError('rates must map existing integer fee IDs to new rates')
    if fraud_aci is not None and fraud_aci not in tuple('ABCDEFG'):
        raise ValueError('fraud_aci must be an ACI letter A through G')
    attributes = {k: merchants[0][k] for k in ('account_type', 'merchant_category_code', 'capture_delay')}
    eligible = _filter(rules, dict(**attributes, monthly_volume=volume, monthly_fraud_level=fraud/volume))
    groups = {}
    results = []
    for t in rows:
        aci = fraud_aci if fraud_aci is not None and t['has_fraudulent_dispute'] else t['aci']
        domestic = t['issuing_country'] == t['acquirer_country']
        key = t['card_scheme'], t['is_credit'], aci, domestic
        if key not in groups:
            groups[key] = _filter(eligible, dict(card_scheme=key[0], is_credit=key[1],
                                                 aci=aci, intracountry=domestic))
        matched = groups[key]
        amounts = {r['ID']: _fee(r, t['eur_amount'], rates) for r in matched}
        results.append(dict(t, aci=aci, fee_ids=list(amounts), fee_amounts=amounts,
                            mean_fee=math.fsum(amounts.values()) / len(amounts) if amounts else None))
    return results
