"""One real request, no benchmark labels or CSV. Run from the project root."""
import json
from dataclasses import asdict

from core.llm import VertexModelClient


def main():
    schema = {
        'type': 'object',
        'properties': {'answer': {'type': 'integer'}},
        'required': ['answer'],
        'additionalProperties': False,
    }
    with VertexModelClient() as client:
        result = client.generate(
            [{'role': 'user', 'content': 'What is 2 + 2? Return the answer as JSON.'}],
            response_schema=schema,
        )
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    if result.error:
        raise SystemExit(1)
    if json.loads(result.text) != {'answer': 4}:
        raise SystemExit('Unexpected smoke-test answer')


if __name__ == '__main__':
    main()
