"""Shared assertions appended to helper source for isolated sandbox validation."""

def check_range_helpers():
    checks = 0
    cases = [
        (parse_scaled_number('7.2%'), Decimal('0.072')),
        (parse_scaled_number('100k'), Decimal('100000')),
        (parse_scaled_number('1m'), Decimal('1000000')),
        (matches_numeric_range('0.075', '7.2%-7.7%', endpoints=(True, False)), True),
        (matches_numeric_range('0.072', '7.2%-7.7%', endpoints=(True, False)), True),
        (matches_numeric_range('0.077', '7.2%-7.7%', endpoints=(True, False)), False),
        (matches_numeric_range('0.077', '7.2%-7.7%', endpoints=(True, True)), True),
        (matches_numeric_range('0.071', '7.2%-7.7%', endpoints=(True, True)), False),
        (matches_numeric_range('0.09', '>8.3%'), True),
        (matches_numeric_range('0.083', '>8.3%'), False),
        (matches_numeric_range('0.083', '<=8.3%'), True),
        (matches_numeric_range('0.083', '>=8.3%'), True),
        (matches_numeric_range(150000, '100k-1m', endpoints=(True, False)), True),
        (matches_numeric_range(1000000, '100k-1m', endpoints=(True, False)), False),
        (matches_numeric_range(99999, '<100k'), True),
        (matches_numeric_range(100000, '<100k'), False),
        (matches_numeric_range(5000001, '>5m'), True),
        (matches_numeric_range(-2, '-3--1', endpoints=(True, True)), True),
        (matches_numeric_range(2, '2'), True),
        (matches_numeric_range(None, None), True),
        (matches_capture_delay('1', '<3'), True),
        (matches_capture_delay('3', '<3'), False),
        (matches_capture_delay('5', '3-5', endpoints=(True, True)), True),
        (matches_capture_delay('6', '>5'), True),
        (matches_capture_delay('manual', 'manual'), True),
        (matches_capture_delay('immediate', 'manual'), False),
        (matches_capture_delay('immediate', '<3'), False),
        (matches_capture_delay(0, 'immediate'), False),
    ]
    for field, value, other in [('account_type', 'H', 'R'),
                                ('merchant_category_code', 5812, 5942),
                                ('aci', 'B', 'E')]:
        cases.extend([
            (matches_fee_list(value, None, field), True),
            (matches_fee_list(value, [], field), True),
            (matches_fee_list(value, [value], field), True),
            (matches_fee_list(value, [other], field), False),
        ])
    cases.append((matches_fee_list(5812, [], 'merchant_category_code')
                  and matches_fee_list('E', ['B', 'C'], 'aci'), False))
    for actual, expected in cases:
        assert actual == expected, (actual, expected)
        checks += 1
    rejected = [
        lambda: matches_numeric_range(1, '0-2'),
        lambda: matches_numeric_range(1, '0-2', endpoints=(1, 0)),
        lambda: matches_numeric_range(1, '2-0', endpoints=(True, True)),
        lambda: matches_numeric_range('.075', '7%-8', endpoints=(True, True)),
        lambda: matches_numeric_range(float('nan'), '<3'),
        lambda: matches_numeric_range(float('inf'), '<3'),
        lambda: matches_numeric_range(True, '<3'),
        lambda: matches_numeric_range(None, '<3'),
        lambda: matches_numeric_range(1, []),
        lambda: matches_numeric_range(1, ''),
        lambda: matches_numeric_range(1, 'unknown'),
        lambda: parse_scaled_number('7.2%%'),
        lambda: parse_scaled_number('NaN'),
        lambda: matches_fee_list('B', 'B', 'aci'),
        lambda: matches_fee_list(5812, ['5812'], 'merchant_category_code'),
    ]
    for operation in rejected:
        try:
            operation()
        except ValueError:
            checks += 1
        else:
            raise AssertionError('Invalid input was accepted')
    return checks


print('RANGE_HELPER_CHECKS=' + str(check_range_helpers()))
