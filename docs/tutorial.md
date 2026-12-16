# Reproduce the results and run the demo

## 1. Rebuild the tables and charts offline

From the repository root, Python 3.11+ alone can rescore all development
attempts and reconstruct the full benchmark table.

```sh
python3 -m scripts.reproduce --tables-only
```

For plotting, install uv with `python3 -m pip install uv` if needed.
Install the locked packages once while online. Then disconnect if desired.

```sh
uv sync --locked --extra analysis
uv run --offline --no-sync python -m scripts.reproduce
uv run --offline --no-sync python -m unittest discover -s tests
```

Expect 113, 162, 145 and 274 correct out of 450. Inspect the
[development charts](../reports/dev10-figures/dev10-comparison.png) and
[full accuracy chart](../figures/full_accuracy.png). The [input notes](../reports/inputs/README.md)
explain the limits of reproducing hosted scores. Font rendering can vary by platform.
The [architecture diagram](../figures/a6.svg) is a static design illustration.
Its [source](../figures/a6.mmd) can be rendered locally with a preinstalled
Mermaid CLI and browser using `mmdc -i figures/a6.mmd -o figures/a6.svg`.

For interactive analysis, run `uv sync --locked --extra analysis --extra notebook`,
open [report_analysis.ipynb](../notebooks/report_analysis.ipynb) in a Jupyter
editor, select the repository's .venv Python kernel and run all cells.
No cloud account, Docker or inference is needed. Use `--no-sync` for later
uv runs to keep optional packages installed.

## 2. Preview the CSV demo without credentials

```sh
uv run --offline --no-sync python -m examples.ask_csv --architecture A3 --csv data/dabench/da-dev-tables/titanic.csv --question "How many passengers in third class survived?" --constraints "Count Pclass = 3 and Survived = 1." --prepare-only
```

Expect a task preview with 891 rows. This only prepares inputs.

## 3. Optional live setup (billable)

Set `project` in your local `config.json` to your own billing project **before**
running the provider check. Keep private settings and credentials out of Git.

Run commands from the repository root. Install Python 3.11+, uv, Docker with
Linux containers, and the Google Cloud CLI. Allow Docker at least one CPU and
enough memory for the 512 MiB sandbox plus the engine. Start Docker before
running live experiments. A Google Cloud project with billing and Vertex model
access is needed for live requests. Offline tests and input previews need no
cloud credentials.


```sh
uv sync --locked
uv run python -m unittest discover -s tests -v
docker version
docker build -t genai-sandbox:py311-v1 .
gcloud auth application-default login
uv run python -m examples.check_vertex
```

Use [config.example.json](../config.example.json) as a shareable settings reference.
Keep Application Default Credentials outside the repo. The
checked-in model identifier is `gemini-3.5-flash-lite`, location `global`.
The Vertex smoke test makes one paid request. Docker is built from the pinned
base image and packages. Architecture-specific builds can have different image
IDs. Keep the same ID across conditions within a new comparison.

## 4. Interactive CSV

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

## 5. DABstep development comparison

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

## 6. Run A6 with memory and domain tools

After fetching the context files and running the memory builder above, copy the
printed seven-record snapshot path into the variable below. Use the same
snapshot and sandbox image for all conditions. The preview checks input hashes
and should report A6+memory+domain-tools, ten IDs, a cap of 60 calls and zero
calls made.

```sh
SNAPSHOT="/replace/with/printed/snapshot/path"
uv run python -m examples.run_dabstep --architecture A6 --domain-tools --memory-snapshot "$SNAPSHOT" --task-id 5 49 70 1273 1305 1464 1681 1753 1871 2697 --prepare-only
```

For **paid inference**, run the following command. Omit `--domain-tools` and
choose a different directory to evaluate the predicate-only version.

```sh
uv run python -m examples.run_dabstep --architecture A6 --domain-tools --memory-snapshot "$SNAPSHOT" --task-id 5 49 70 1273 1305 1464 1681 1753 1871 2697 --output-dir result/dabstep/my-a6-dev
```

Inspect `report.json` and `summary.csv` in that directory. The historical run
scored 8/10. As examples, task 70 returned the correct `Not Applicable`, while
task 49 returned `A. NL` instead of `B. BE` because both scripts used fraud
totals instead of rates. See the [case analysis](../reports/DABstep-A6-smoke.md).

To preview the 450-question selection, use the following command.

```sh
uv run python -m examples.run_dabstep --architecture A6 --domain-tools --memory-snapshot "$SNAPSHOT" --selection experiments/dabstep_full450.json --prepare-only
```

Removing `--prepare-only` and adding `--output-dir result/dabstep/my-a6-full`
allows up to 2,700 **billable** model calls. The historical run used 2,188
calls and cost an estimated USD 8.61 at the [report rates](../reports/inputs/README.md).
The default split requires external scoring. Completion does not measure accuracy.
For the full baselines, omit `--domain-tools`, change the architecture to A2 or
A4 and keep memory. For A1 also omit `--memory-snapshot`. Use separate outputs.

## Reproduction limits and recovery

If interrupted, repeat the same command and output path with identical inputs.
If the manifest differs, use a new directory. Fresh results can vary with the
provider, prompts, helper revisions and image. The original full run used
[batched execution](../examples/full_a6.py) with historical snapshot and
image hashes. The general runner above accepts a locally built snapshot.
Full historical traces and exact sandbox images are outside Git. Use
[offline inputs](../reports/inputs/README.md) to reproduce the paper's numbers
or [troubleshooting](reproduction.md#troubleshooting) for live setup issues.
