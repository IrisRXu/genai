# Run the demo and reproduce the evaluation

Run commands from the repository root. Install Python 3.11+, uv, Docker with
Linux containers, and the Google Cloud CLI. Allow Docker at least one CPU and
enough memory for the 512 MiB sandbox plus the engine. Start Docker before
running live experiments. A Google Cloud project with billing and Vertex model
access is needed for live requests. Offline tests and input previews need no
cloud credentials.

## Setup

```sh
uv sync --locked
uv run python -m unittest discover -s tests -v
docker version
docker build -t genai-sandbox:py311-v1 .
gcloud auth application-default login
uv run python -m examples.check_vertex
```

Set `project` in your local `config.json` to your Google Cloud project ID.
Use [config.example.json](../config.example.json) as a shareable settings reference.
Keep Application Default Credentials outside the repo. The
checked-in model identifier is `gemini-3.5-flash-lite`, location `global`.
The Vertex smoke test makes one paid request. Docker is built from the pinned
base image and packages. Architecture-specific builds can have different image
IDs. Keep the same ID across conditions within a new comparison.

## Interactive CSV

```sh
uv run python -m examples.ask_csv --architecture A3 --csv data/dabench/da-dev-tables/titanic.csv
```

Enter “How many passengers in third class survived?” and “Count Pclass = 3 and
Survived = 1.” The reference count is 119. See [CLI inputs and examples](../examples/ask_csv.md).
Add `--prepare-only` to preview the task. The model receives metadata, sample
rows and bounded observations. Only use CSVs you can share with the provider.

For a Docker error, confirm the server appears under `docker version` and
inspect the image with `docker image inspect genai-sandbox:py311-v1`. For a
credential or model error, rerun the Vertex check after verifying the project
and account. For a temporary 429, pause concurrent runs and space out retries.
For a DNS failure after switching networks, verify connectivity before
retrying. The benchmark runner uses one provider attempt per model call.

## DABstep development comparison

```sh
uv run python -m scripts.fetch_dabstep
uv run python -m scripts.fetch_dabstep --verify-only
uv run python -m examples.run_dabstep --architecture A2 --task-id 5 49 70 1273 1305 1464 1681 1753 1871 2697 --prepare-only
uv run python -m examples.run_dabstep --architecture A2 --task-id 5 49 70 1273 1305 1464 1681 1753 1871 2697 --output-dir result/dabstep/dev10-evidence-v3-A2
```

Use the same IDs for A1, A3, A4 and A5. A1 budgets one model call and one
execution per question. Other architectures share a cap of six model calls
and five Python executions, including any planner, retrieval or verifier call
that uses a model turn. A5 uses a planner/coder/verifier workflow. Use a new
output directory for each condition. A matching run manifest allows resumption
of missing task attempts. Use the original folder and settings after an
interruption.

For memory-enabled conditions, build a snapshot locally and pass the printed
path with `--memory-snapshot PATH` to A2, A4 or A5. Keep the same snapshot and
prefetch policy across conditions. The default builder runs helper tests inside
Docker. Its `--rules-only` option is useful for an offline check but differs
from the evaluated seven-record snapshot.

```sh
uv run python -m scripts.build_dabstep_memory
```

The runner writes `run_manifest.json`, task traces, `report.json` and
`summary.csv` under the chosen directory. The manifest records model and
generation settings, image ID, input hashes, prompts and memory configuration.
The original scorer's numeric extraction can miss a sign difference. Review
the separately recorded sign diagnostic on numerical tasks.

## Results and reproduction limits

The repository includes the [development and pilot tables](../reports/DABstep-demo-results.md),
the earlier A1 dev predictions, and the selection manifests. The later
comparison uses a separate A1 run from the earlier A1-only report. Use the
same comparison run for all metrics in one table.

`python -m examples.demo_results` regenerates the published table when the
original local run directories are present. `python -m examples.demo_trace`
replays a saved case. The distributed repository snapshot omits the ignored raw
run directories and exact historical memory snapshot. Obtain those from the
team's experiment machine to regenerate the published tables and replays
without new inference. Fresh runs verify the workflow, with outputs subject to
provider variation. See the [original demo guide](../reports/DABstep-demo-guide.md)
for the historical folder names and expansion commands.

The 30 default-split pilot records completion and resource use. Refer to
`experiments/dabstep_manipulation30.json` for its frozen selection. The 420-task
selection completes coverage when assembled with the 30 pilot predictions.
The uploaded snapshot contains no hosted score receipt. Keep default-split
completion separate from answer accuracy.

The published cost estimates use USD 0.30 per million uncached input tokens
and USD 2.50 per million output tokens, including reported thinking tokens.
Actual billing can differ. The ten-question comparison reported roughly
0.015–0.130 USD per correct answer where estimated. The CSV demo uses up to
six model requests per question. [Provider pricing](https://cloud.google.com/model-garden/pricing)

For offline analysis of the shared aggregates, run:

```sh
uv run python -m examples.summarize_dabstep
```

The [comparison CSV](../reports/dabstep_development_comparison.csv) transcribes
the six rows from the saved demo summary and A3's accuracy, calls and rounded
token count from the final slides. Empty fields are absent from those sources.
This command reproduces the summary and comparison directly from those archived
aggregates. Use the raw report generator to recompute aggregates from attempts.
