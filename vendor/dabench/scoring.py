"""Verbatim scoring primitives from InfiAgent/InfiAgent.

Apache-2.0; see LICENSE and NOTICE. Extracted from pinned upstream source.
"""
import re


def extract_format(input_string):
    pattern = r"@(\w+)\[(.*?)\]"
    matches = re.findall(pattern, input_string)
    answer_names = [match[0] for match in matches]
    answers = [match[1] for match in matches]
    return answer_names, answers

def is_equal(response, label):
    if response == label:
        return True
    else:
        try:
            return abs(float(response) - float(label)) < 1e-6
        except:
            return False
