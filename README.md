# Data analysis agents on DABstep

How much accuracy does each additional planning, verification or tool step buy?
We compare six Python workflows, from one-shot generation to two independently
executed solutions with shared domain functions.

[Offline analysis](#reproduce-the-paper-without-api-calls) · [Live setup](#live-vertex-ai-setup) · [CSV demo](#run-the-csv-demo) · [Full API runs](#run-all-450-questions-with-vertex-ai)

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

## Live Vertex AI setup

Use Python 3.11+, uv, Docker with Linux containers, and the Google Cloud CLI.
Run the commands below from the repository root in Bash or zsh. Start Docker
and set `project` in your local `config.json` to **your own Google Cloud project**
with billing enabled and Vertex AI model access. See [example settings](config.example.json).
The experiments used `gemini-3.5-flash-lite` in `global`. Keep credentials outside Git.

```sh
uv sync --locked --extra analysis
docker version
docker build -t genai-sandbox:py311-v1 .
gcloud auth application-default login
```

Optional connectivity check (one **paid** request). Expect a response containing `4`.

```sh
uv run --no-sync python -m examples.check_vertex
```

## Run the CSV demo

After [live setup](#live-vertex-ai-setup), launch the interactive CLI.
Each question can use up to six **billable** model calls. The model receives
metadata, sample rows and execution output. Only use data you can share.

```sh
uv run --no-sync python -m examples.ask_csv --architecture A3 --csv data/dabench/da-dev-tables/titanic.csv
```

Enter the following at the two prompts. Press Enter to skip optional constraints.

```text
Question: How many passengers in third class survived?
Constraints (Enter to skip): Count Pclass = 3 and Survived = 1.
```

Expected output is `Answer: 119`, followed by model calls, Python runs and elapsed
time. Replace the CSV path to ask about your own data. Use A2 for ReAct or A3
for inline planning. For a local preview without Docker or API calls, run this
noninteractive version with `--prepare-only`. It shows the 891-row input metadata.

```sh
uv run --no-sync python -m examples.ask_csv --architecture A3 --csv data/dabench/da-dev-tables/titanic.csv --question "How many passengers in third class survived?" --constraints "Count Pclass = 3 and Survived = 1." --prepare-only
```

## Run all 450 questions with Vertex AI

**1. Prepare shared inputs.** After [live setup](#live-vertex-ai-setup), download
and verify the pinned data, then build one Docker-tested memory snapshot.
Keep the same terminal open so the variables remain available. These commands
make no model calls.

```sh
uv run --no-sync python -m scripts.fetch_dabstep
uv run --no-sync python -m scripts.fetch_dabstep --verify-only
SELECTION=experiments/dabstep_full450.json
SNAPSHOT=$(uv run --no-sync python -m scripts.build_dabstep_memory | uv run --no-sync python -c 'import json, sys; print(json.load(sys.stdin)["snapshot"])')
echo "$SNAPSHOT"
```

**2. Check the selection for free.** Confirm the snapshot path above is present.
The preview should report `A6+memory+domain-tools`, 450 task IDs, a cap of
2,700 calls and zero calls made.

```sh
uv run --no-sync python -m examples.run_dabstep --architecture A6 --selection "$SELECTION" --memory-snapshot "$SNAPSHOT" --domain-tools --prepare-only
```

**3. Launch paid runs.** Run any line individually or all four in sequence.
A1 allows 450 model calls. A2, A4 and A6 allow up to 2,700 each, for a combined
ceiling of **8,550 calls**. The historical A6 run used 2,188 calls at an
estimated USD 8.61. Actual charges vary. All four commands use the same
450 questions. Only A6 enables domain tools.

```sh
uv run --no-sync python -m examples.run_dabstep --architecture A1 --selection "$SELECTION" --output-dir result/dabstep/full-A1
uv run --no-sync python -m examples.run_dabstep --architecture A2 --selection "$SELECTION" --memory-snapshot "$SNAPSHOT" --output-dir result/dabstep/full-A2-memory
uv run --no-sync python -m examples.run_dabstep --architecture A4 --selection "$SELECTION" --memory-snapshot "$SNAPSHOT" --output-dir result/dabstep/full-A4-memory
uv run --no-sync python -m examples.run_dabstep --architecture A6 --selection "$SELECTION" --memory-snapshot "$SNAPSHOT" --domain-tools --output-dir result/dabstep/full-A6-tools
```

**4. Inspect and score.** Each output folder contains `run_manifest.json`,
per-task traces, `report.json` with completion and usage, and a prediction
file such as `A6-predictions.jsonl`. Submit predictions to the
[DABstep leaderboard](https://huggingface.co/spaces/adyen/DABstep) for scoring.
Local accuracy is `null` because the default split has hidden labels.
New runs do not update the archived paper results. The same settings can
produce different answers across runs.

To resume an interrupted run, repeat its command with the same code, data,
snapshot, settings and output directory. For a fresh trial, change the output
directory. See the [tutorial](docs/tutorial.md) for a smaller labeled run and
[troubleshooting](docs/reproduction.md#troubleshooting) for common failures.

## Repository guide

| Area | Entry points |
|---|---|
| Demo and experiments | [Interactive CLI](examples/ask_csv.md), [benchmark runner](examples/run_dabstep.py), [task selections](experiments/) |
| Agent design | [Architecture](design.md), [specification](spec.md), [A6 diagram](figures/a6.png), [Mermaid source](figures/a6.mmd) |
| Implementation | [Controllers](agents/), [model and sandbox](core/), [domain tools](memory_assets/fee_tools.py), [evaluation](evaluation/) |
| Analysis | [A6 cases](reports/DABstep-A6-smoke.md), [offline pipeline](scripts/reproduce.py), [tests](tests/) |
| Reproduction | [Troubleshooting](docs/reproduction.md), [DABstep data](data/dabstep/README.md), [CSV data](data/dabench/README.md), [example settings](config.example.json) |
| Archive | [Earlier experiments](docs/runner-history.md), [preliminary comparison](reports/DABstep-demo-results.md), [rubric review](docs/rubric.md) |
