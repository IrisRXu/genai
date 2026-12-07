"""Run handwritten development cases in Docker; no model call or label access."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from textwrap import dedent

from core.sandbox import DockerSandbox


EXAMPLE_CODE = {
    0: dedent('''\
        import pandas as pd
        df = pd.read_csv("/data/test_ave.csv")
        mean = df["Fare"].mean()
        print(f"@mean_fare[{mean:.2f}]")
    '''),
    5: dedent('''\
        import pandas as pd
        df = pd.read_csv("/data/test_ave.csv")
        df["FamilySize"] = df["SibSp"] + df["Parch"]
        correlation = df["FamilySize"].corr(df["Fare"], method="pearson")
        print(f"@correlation_coefficient[{correlation:.2f}]")
    '''),
    724: dedent('''\
        import pandas as pd
        df = pd.read_csv("/data/auto-mpg.csv")
        acceleration = df["acceleration"]
        z_scores = (acceleration - acceleration.mean()) / acceleration.std(ddof=0)
        cleaned = acceleration[z_scores.between(-3, 3, inclusive="both")]
        mean = cleaned.mean()
        std = cleaned.std(ddof=0)
        print(f"@mean_acceleration[{mean:.2f}]")
        print(f"@std_acceleration[{std:.2f}]")
    '''),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--question-id', type=int, choices=sorted(EXAMPLE_CODE), default=0)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / 'config.json').read_text())
    questions = [json.loads(line) for line in
                 (root / 'data/dabench/da-dev-questions.jsonl').read_text().splitlines()
                 if line.strip()]
    matches = [question for question in questions if question['id'] == args.question_id]
    if len(matches) != 1:
        raise SystemExit(f'Expected one local question record for ID {args.question_id}')
    question = matches[0]
    sandbox = DockerSandbox()
    result = sandbox.execute(
        EXAMPLE_CODE[args.question_id],
        [str(root / 'data/dabench/da-dev-tables' / question['file_name'])],
        config['execution_timeout_seconds'],
    )
    print(json.dumps({
        'question_id': question['id'], 'level': question['level'],
        'image_id': sandbox.image_id, **asdict(result),
    }, indent=2))
    if not result.succeeded:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
