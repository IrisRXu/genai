"""Run handwritten question-0 code in Docker; no model call or label access."""
import json
from dataclasses import asdict
from pathlib import Path

from core.sandbox import DockerSandbox


def main():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / 'config.json').read_text())
    sandbox = DockerSandbox()
    result = sandbox.execute(
        'import pandas as pd\n'
        'df = pd.read_csv("/data/test_ave.csv")\n'
        'mean = df["Fare"].mean()\n'
        'print(f"@mean_fare[{mean:.2f}]")\n',
        [str(root / 'data/dabench/da-dev-tables/test_ave.csv')],
        config['execution_timeout_seconds'],
    )
    print(json.dumps({'image_id': sandbox.image_id, **asdict(result)}, indent=2))
    if not result.succeeded:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
