# Data analysis agents on DABstep

How much accuracy does each additional planning, verification or tool step buy?
We compare six Python workflows, from one-shot generation to two independently
executed solutions with shared domain functions.

## Reproduce the paper without API calls

Run from a clone with Python 3.11+ and [uv](https://docs.astral.sh/uv/).
Only the initial dependency installation needs internet access.

```sh
uv sync --locked --extra analysis
uv run --offline --no-sync python -m scripts.reproduce
uv run --offline --no-sync python -m unittest discover -s tests
```

For the two CSV tables alone, run `python3 -m scripts.reproduce --tables-only`
with no installation. Neither path requires Docker, credentials, a model,
or downloaded benchmark context. The analysis overwrites the generated
[development table](reports/dabstep_development_comparison.csv),
[full table](reports/dabstep_full_comparison.csv) and, with plotting installed,
the [development plots](reports/dev10-figures/) and [full chart](figures/full_accuracy.png).

[Notebook](notebooks/report_analysis.ipynb) · [Data sources and limits](reports/inputs/README.md) · [Step-by-step tutorial](docs/tutorial.md)

## Full benchmark

| Run | Configuration | Easy (72) | Hard (378) | Overall (450) |
|---|---|---:|---:|---:|
| A1 | One-shot | 75.00% | 15.61% | 25.11% |
| A2 | ReAct + memory | 77.78% | 28.04% | 36.00% |
| A4 | Dedicated planner + memory | 73.61% | 24.34% | 32.22% |
| A6 | Independent verification + memory + domain tools | 88.89% | 55.56% | **60.89%** |

![Easy and Hard accuracy by run](figures/full_accuracy.png)

The offline analysis rescores 90 public development predictions and reconstructs
overall benchmark accuracy from archived leaderboard split percentages. Hidden
labels are unavailable. The full comparison changes tools and coordination together.

## Try the CSV demo

Preview the bundled sample locally. Remove `--prepare-only` only after following
the [live setup](docs/tutorial.md) for Docker and paid Vertex AI access.

```sh
uv run --offline --no-sync python -m examples.ask_csv --architecture A3 --csv data/dabench/da-dev-tables/titanic.csv --prepare-only
```

Enter `How many passengers in third class survived?` and the constraint
`Count Pclass = 3 and Survived = 1.` Preview shows metadata for 891 rows.
The expected live answer is 119.

## Repository guide

| Area | Entry points |
|---|---|
| Demo and experiments | [Interactive CLI](examples/ask_csv.md), [benchmark runner](examples/run_dabstep.py), [task selections](experiments/) |
| Agent design | [Architecture](design.md), [specification](spec.md), [A6 diagram](figures/a6.png), [Mermaid source](figures/a6.mmd) |
| Implementation | [Controllers](agents/), [model and sandbox](core/), [domain tools](memory_assets/fee_tools.py), [evaluation](evaluation/) |
| Analysis | [A6 cases](reports/DABstep-A6-smoke.md), [offline pipeline](scripts/reproduce.py), [tests](tests/) |
| Reproduction | [Troubleshooting](docs/reproduction.md), [DABstep data](data/dabstep/README.md), [CSV data](data/dabench/README.md), [example settings](config.example.json) |
| Archive | [Earlier experiments](docs/runner-history.md), [preliminary comparison](reports/DABstep-demo-results.md), [rubric review](docs/rubric.md) |
