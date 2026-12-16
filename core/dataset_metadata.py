"""Deterministic CSV metadata reusable by all architectures; no labels/analysis."""
import csv
import json
from pathlib import Path


def csv_metadata(path: str | Path) -> str:
    """Describe raw headers, coarse types and first five rows with stdlib CSV.

    Type guesses inspect nonempty values in the full CSV. They are hints, not
    pandas dtypes or schema guarantees. No data is cleaned or transformed.
    """
    samples = []
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.reader(handle)
        headers = next(reader, None)
        if headers is None or not headers:
            raise ValueError('CSV must contain a nonempty header row')
        types = [set() for _ in headers]
        count = 0
        for row in reader:
            if not row:
                continue
            if len(row) != len(headers):
                raise ValueError('CSV row width does not match the header')
            count += 1
            if len(samples) < 5:
                samples.append(row)
            for kinds, value in zip(types, row):
                # Once text is seen it dominates the final type. Avoid two
                # failed numeric conversions for every remaining text cell.
                if value == '' or 'text' in kinds:
                    continue
                try:
                    int(value)
                    kinds.add('integer')
                except ValueError:
                    try:
                        float(value)
                        kinds.add('number')
                    except ValueError:
                        kinds.add('text')
    inferred = [
        'text' if 'text' in kinds else 'number' if 'number' in kinds
        else 'integer' if kinds else 'unknown'
        for kinds in types
    ]
    return json.dumps({
        'parser': 'Python csv.reader; type guesses inspect nonempty raw values',
        'row_count': count, 'column_names': headers,
        'column_type_guesses': inferred, 'first_five_rows': samples,
        'note': 'Empty header names are preserved; pandas may rename them. Sample cells are raw strings.',
    }, ensure_ascii=False, indent=2)
