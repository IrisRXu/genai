# Data analysis agent comparison

Compare six Python data analysis workflows on DABstep, from one-shot generation
and ReAct to planning, verification, and multi-agent analysis with domain tools.
The repository also supports InfiAgent-DABench and an interactive CSV demo.

- [Setup and tutorial](docs/tutorial.md) · [Interactive CSV demo](examples/ask_csv.md)
- [System design](design.md) · [Specification](spec.md) · [A6 implementation](agents/multi_agent.py)
- [Development results and expansion estimate](reports/DABstep-demo-results.md) · [Repository rubric audit](docs/repository_audit.md)
- [Reproduction guide](docs/reproduction.md) · [Report analysis notebook](notebooks/report_analysis.ipynb)

## DABstep results

Across 450 questions, A6 with memory and domain tools achieved 60.89% accuracy
overall and 55.56% on Hard questions. A2 and A4 in the chart also used memory.

![Easy and Hard accuracy by run](figures/full_accuracy.png)

[A6 architecture](figures/a6.png) · [Mermaid source](figures/a6.mmd) · [Seaborn chart script](figures/full_accuracy.py)


## Start here

Run commands from the repository root. Python 3.11+ is required. For the locked
host environment, install `uv` if needed with `python3 -m pip install uv`, then:

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
# Reproduce a committed result table, without Docker, credentials or downloads:
uv run --locked python -m scripts.analyze_report reports/dabstep_a1_dev10_20261207.json
```

The last command recomputes 3/10 correct, 10 completed, 10 model calls and 88,584
total tokens from the saved first A1 dev10 trial. CSV goes to stdout; redirect it
to a file if desired. This is a historical trial, distinct from later demo runs.
Unknown token totals remain blank and token coverage is reported explicitly.
Missing rows, duplicate attempts and incompatible task sets are rejected.

For live experiments, configure external ADC, confirm the project/model in
`config.json`, start Docker and build the image using the sections below.
Prepare DABstep with `python3 scripts/fetch_dabstep.py`, then verify it with
`python3 scripts/fetch_dabstep.py --verify-only`. Downloads are hash-checked.
`uv run python -m examples.run_dabstep --architecture all --prepare-only`
verifies shared inputs without inference. Removing `--prepare-only` makes paid
model calls. `all` means A1/A2/A3; A4 and A5 are explicit separate conditions.

Review [rubric coverage and validation](docs/rubric.md) and
[experiment setup and troubleshooting](docs/reproduction.md) before submission.
The sections below preserve the development history; later versioned sections
supersede earlier behavior. Current policies are `planner-v3`,
`dabstep-evidence-v3`, `dedicated-planner-v1` and `semantic-review-v1`.

| Directory | Responsibility |
| --- | --- |
| `core/` | Contracts, Vertex client, isolated Docker execution, CSV metadata |
| `agents/` | A1, ReAct, planning, verification and frozen memory |
| `evaluation/` | Dataset loaders and pinned scorer adapters |
| `examples/` | Runnable experiment orchestration, scoring and demos |
| `experiments/` | Preselected task sets and run budgets |
| `scripts/` | Asset fetching, memory building, report merging and analysis |
| `tests/` | Unit tests, mocked integration tests and opt-in Docker checks |
| `reports/` | Committed historical results and presentation material |

`evaluation/runner.py` and `evaluation/metrics.py` are historical placeholders;
the working runners and metric aggregation live in `examples/run_hard10.py`
and `examples/run_dabstep.py`. No caller should rely on the placeholders.

## Starter checks

Python 3.11+; no third-party dependencies needed for these checks:

```sh
python3 -m unittest discover -s tests -v
```

`core/schemas.py` defines the shared contracts and strict model-action parser.
`agents/prompts.py` renders identical benchmark context without labels.
`core/llm.py` includes the shared `ModelClient` protocol and its concrete
`VertexModelClient` implementation. `core/sandbox.py` implements `DockerSandbox`
behind the shared `Sandbox` protocol. `agents/baseline.py` implements A1 through
these two shared interfaces. Use the benchmark-specific runners for the other architectures.
Deterministic scoring is implemented in `evaluation/evaluator.py`.
Standalone checks can call Gemini or run handwritten code in Docker; the A1
entry point below asks Gemini to generate the code itself.

## Shared Vertex client

Use Python 3.11+ with `google-genai==3.7.0` (pinned in `pyproject.toml`):

```sh
python -m pip install google-genai==3.7.0
```

Use external ADC, as in the original successful Vertex test. If not configured,
run `gcloud auth application-default login`. Credentials must stay outside the
repository and sandbox. `config.json` holds non-secret project/model settings.

From the project root, make **one real, billable request** with:

```sh
python -m examples.check_vertex
```

It asks 2+2 with a JSON response schema and prints a serialized `ModelResponse`.
It does not load benchmark data or labels. The checked-in model remains
`gemini-3.5-flash-lite`; the earlier personal test used `gemini-3.5-flash`.
Verify the team model is accessible; no automatic model substitution occurs.

Validated locally in the `genai` Conda environment (Python 3.12.16, SDK 3.7.0):
the shared client returned `{"answer": 4}` from `gemini-3.5-flash-lite` in about
2 seconds, with 59 input / 10 output / 69 total tokens. Thinking usage was not
provided and remained `None`. All 15 offline contract/client tests passed.

Use the same client in A1/A2/A3:

```python
from core.llm import VertexModelClient

with VertexModelClient() as llm:
    response = llm.generate(
        messages=[{'role': 'user', 'content': 'Your rendered task packet'}],
        response_schema=None,
        settings=None,
    )
    if response.error is not None:
        print(response.error)
    else:
        print(response.text)
```

Messages contain exactly `role` and string `content`. Roles are `system`, `user`,
and `assistant` (or SDK-native `model`); system messages must come first. Execution
observations are user messages. `response_schema` is a JSON Schema dict; providing
it requests JSON output. Action parsing/validation remains the controller's job.

Each `generate` makes one SDK generation request with a 120-second HTTP timeout.
SDK HTTP retries, automatic function calling, and automatic continuation are
disabled to avoid hidden extra model requests. API errors return `ModelResponse`
with `error`; invalid local inputs/settings raise before calling the model. Empty
or blocked output returns an error while preserving available usage. Each return
can be stored by the controller as one model trace event; the client does not
write its own files. Authentication/client initialization errors propagate.

Provider counts map directly to `usage.input_tokens` (prompt), `output_tokens`
(candidates), `thinking_tokens` (thoughts), and `total_tokens` (provider total).
Unavailable fields remain `None`; total is never recomputed or increased by
thinking tokens. `raw_usage` preserves all provider usage fields, including
cache counts. Text excludes thought parts. Requested/returned model identities
and request duration are recorded; cost calculation is evaluator-owned.

`generation_settings` supplies shared defaults; per-call `settings` can override
temperature, top_p/top_k, output limit, stop sequences, seed and thinking config.
The model always uses one candidate. Generation defaults are currently empty:
temperature/output/thinking still need validation and freezing before the pilot.

Offline checks (SDK tests mock transport and never use ADC or call Vertex):

```sh
python -m unittest discover -s tests -v
```

## Docker sandbox

Start Docker Desktop and check `docker version` shows both client and server.
Build the image once from the project root (downloads dependencies):

```sh
docker build -t genai-sandbox:py311-v1 .
```

The Dockerfile pins Python 3.11.11 by base-image digest. Analytical dependencies,
including transitive packages, are pinned in `sandbox-requirements.txt`: pandas
2.2.3, NumPy 2.2.6 and SciPy 1.15.3. `.dockerignore` allows only the Dockerfile and
dependency list into the build context; no project code, CSVs, labels or ADC are
baked into the image. Host Python and container Python are independent.

Run a development case using handwritten Python, with **no Gemini call**:

```sh
python -m examples.check_sandbox
```

The default is question 0 (easy). Select either added case explicitly:

```sh
python -m examples.check_sandbox --question-id 5
python -m examples.check_sandbox --question-id 724
```

Question 5 (medium) constructs `FamilySize` and calculates its correlation with
fare. Question 724 (hard) filters acceleration outliers with Z-scores, then
calculates the remaining mean and population standard deviation (`ddof=0`).
These commands read question metadata and mount only that case's CSV; they do
not read labels. They are handwritten calculation examples, **not A1 model
predictions or a scored architecture comparison**. The added CLI cases have not
been executed or tested as part of this update, at the user's request.

Expected stdout for question 0 is `@mean_fare[34.65]`; question 5 is
`@correlation_coefficient[0.21]`; question 724 has
`@mean_acceleration[15.49]` and `@std_acceleration[2.68]` on separate lines.
Each command prints question ID, upstream level, the actual immutable image ID
and serialized `ExecutionResult`. To call from agents:

```python
from core.sandbox import DockerSandbox

sandbox = DockerSandbox()
result = sandbox.execute(
    code='import pandas as pd\nprint(pd.read_csv("/data/test_ave.csv")["Fare"].mean())',
    task_files=['data/dabench/da-dev-tables/test_ave.csv'],
    timeout_seconds=30,
)
```

Use one shared sandbox configuration for all architectures. The default approved
data root is `data/dabench/da-dev-tables`. Only requested, existing CSV files
inside it are accepted (including after resolving symlinks). Each is mounted
individually read-only as `/data/<basename>`; duplicate basenames are rejected.
Neither the data directory nor the project directory is mounted wholesale.
Generated code is a separate read-only temporary script and is never interpolated
into shell commands. A fresh container/process is created for every execution;
no variables or generated artifacts carry over, including between A2/A3 steps.

Runtime controls in `config.json`: UID/GID 10001, no external network, read-only
root, all capabilities dropped, no privilege escalation, 512 MiB RAM with swap
disabled, 1 CPU, 64 processes/threads, and a 64 MiB temporary `/tmp`. The temp
mount is `noexec,nosuid,nodev`. No credentials or Docker socket are mounted.
Containers use Docker's default seccomp policy. This provides isolation for the
MVP, not a formal guarantee against hostile code or kernel vulnerabilities.

`stdout` and `stderr` are drained concurrently; each retains at most 8,000
characters plus an explicit truncation marker. Truncation is also recorded in
the existing result flags. Container log storage is disabled, avoiding unbounded
Docker log files. Python failures preserve stderr and the container exit code;
Docker/startup failures populate `error`. On timeout, `timed_out=True` and the
container is forcibly removed along with its child processes. Cleanup errors
are surfaced with the container name; there is no host-execution fallback.

The execution timeout covers attach/start plus Python execution. Image inspection,
container creation and cleanup have separate bounded control-command timeouts.
`duration_seconds` includes startup and cleanup. Images are resolved once per
sandbox object to immutable IDs (exposed as `sandbox.image_id`); execution never
pulls an image. Record this ID in the eventual experiment manifest. Rebuilding a
tag does not change an existing sandbox object's selected image.

Real Docker isolation checks are explicit opt-in; they do not call Gemini:

```sh
GENAI_DOCKER_TESTS=1 python -m unittest discover -s tests -v
```

Validated on Docker Desktop / Linux arm64: all 29 checks passed, including the
7 Docker integration checks for correct question-0 output and pinned libraries,
read-only/non-root controls, blocked external network, fresh runtime state,
resource limits, output bounds, timeout termination and container cleanup.
Without opt-in, the 7 integration checks are skipped. Tests assume a dedicated
run without other concurrently active `genai.sandbox=true` containers.

## Run Baseline A1 with Gemini-generated code

With Docker Desktop running, external ADC available and the sandbox image already
built, run from the project root:

```sh
conda activate genai
python -m examples.run_baseline --question-id 0
python -m examples.run_baseline --question-id 5
python -m examples.run_baseline --question-id 724
```

**Each command makes one real, billable Gemini request**, followed by at most one
Docker execution. The `check_sandbox` command uses handwritten code; this
`run_baseline` command does not import those examples or any official labels.
No reference solution or computed answer is supplied to the model.

The development entry point loads the chosen question, constraints and format,
then uses `core/dataset_metadata.py` to prepare column names, coarse type guesses,
row count and the first five raw CSV rows. Type guesses use the standard-library
CSV parser and are not pandas dtypes. This deterministic metadata helper and the
existing `render_task` should be reused for A2/A3 so initial context is identical.
The benchmark/evaluation owner can replace the development loader with the final
shared loader without changing `BaselineAgent.run(question, files)`.

The model returns exactly one JSON `execute` action. A1 validates it using the
existing action parser, executes the code once, and accepts stdout only when
execution succeeds and all required answer fields are present without duplicates
or truncation. Parsing errors, execution errors, API failures and timeouts are
recorded without another model call. No answer repair or model reformatting is
performed. Result syntax checks are independent of the future upstream scoring
adapter; `status: completed` does **not** mean the answer is correct.

Terminal output shows answer, status, model/execution counts, usage, total agent
latency, termination reason and the saved artifact path. `scored: false` makes
explicit that no automatic correctness evaluation has run. Every attempt writes
a unique, exclusive JSON file in ignored `results/baseline/`, including failures.
The artifact preserves configuration, source revision, CSV hash, immutable image
ID (if resolved), exact task packet, system instruction, action schema, raw model
output, execution observations and ordered trace. Repeating a command makes a
new attempt and preserves the previous result; never select only the best result
when reporting experimental accuracy.

The user ran A1 on IDs 5 and 724 successfully. The subsequent hard-10 experiment
also ran the same A1 implementation, after all 13 baseline/evaluator offline
checks passed. Optional offline checks (no API or Docker calls):

```sh
python -m unittest tests.test_baseline tests.test_evaluator -v
```

## Fixed hard-10 experiment

`experiments/hard10.json` freezes ten new official hard questions and a ten-run
cap before model execution. The batch uses the same model, prompts, default
generation configuration, image, metadata and A1 budgets. Every question runs
once; there is no answer repair, task retry or best-attempt selection. All ten
completed model calls and execution attempts are retained.

First trial: **7/10** whole-question accuracy under the pinned official comparison
rules. ID 178 failed composite-value decimal formatting; ID 572 failed because
the question's `YYYY-MM` format conflicts with its full-date label; ID 662 failed
at runtime due to an unhandled missing Open/Close row. The model identified the
correct SPX date internally for ID 572; its strict failure remains in the report.
The other seven IDs (77, 309, 415, 496, 574, 665, 733) passed all components.

Shareable summary: `reports/baseline_hard10_20261207.json`. Original attempts,
manifest, summary CSV and detailed component scores are in ignored
`results/hard10/a1-hard10-20261207/`. Total model usage: 12,981 input / 2,873
output / 15,854 total tokens; thinking usage was unavailable. No monetary cost
was estimated. The results are exploratory, not a statistically conclusive study.

With the original unchanged code/configuration, regenerate scoring or resume
**only missing** attempts in that directory:

```sh
python -m examples.run_hard10 --output-dir results/hard10/a1-hard10-20261207
```

If all ten artifacts exist and the manifest still matches, this command makes
no new model calls. Manifest changes are rejected, even for complete runs.
The later A2 merge appended its prompt to `agents/prompts.py`, changing that
file's recorded hash without changing A1's prompt. Thus the original directory
will reject resumption on the merged code. Read the existing report directly;
the exact original A1 experiment implementation is preserved in commit `ac051bc`.
A different/new output directory starts another ten-call
trial; it must not be used to replace unsuccessful first-trial predictions.
Labels are parsed for scoring only after all attempts have been saved. Each
selected question remains in the denominator, including empty/failed answers.

After merging A1 and A2, offline discovery passed 45 tests; the 7 opt-in Docker
integration checks were skipped. This integration check made no model calls.

## Second hard batch (hard2)

Ten more official hard questions, disjoint from previous examples/batches, were
selected before execution in `experiments/hard2.json`: 109, 142, 282, 326, 419,
452, 529, 530, 669, 690. Full original data/questions/labels are in `data/dabench`.
The batch used the same A1 model, prompts, generation defaults and call budgets.
All artifacts are in the user-requested **`result/hard2/`** (singular `result`),
which is ignored by Git like the existing `results/` directory.

```sh
python -m examples.run_hard10 --selection experiments/hard2.json --output-dir result/hard2
```

The primary end-to-end result is **9/10**, with 10 successful executions, 10
model calls, 15,268 total tokens and 27.67 seconds summed agent latency. ID 529
was rejected solely for a trailing period outside its answer fields. This is
our controller's overly strict syntax check: the original question format also
includes that period, and the official parser extracts all three correct values.
All ten raw stdout answers match labels under the official comparison functions.
This diagnostic is recorded separately, preserving the original 9/10 score and
all attempts. No model calls were repeated and the validator was not modified.

`result/hard2/report.json` contains primary component scores, `summary.csv` the
table, `failure_analysis.json` the raw-stdout diagnostic, `q<ID>.json` the full
model/execution trace, and `run_manifest.json` the exact frozen configuration
and task packets. Reusing the command with unchanged code/data resumes only
missing runs; a changed manifest is rejected.

## DABstep: A1 baseline first

DABstep adds multi-file business-rule reasoning: payment CSVs, fee/merchant JSON
and full Markdown documentation. Pinned public dev assets are described in
`data/dabstep/README.md`; the unmodified official scorer and CC BY 4.0 attribution
are in `vendor/dabstep/`. This adapter does not reuse DABench output syntax or
comparison rules. DABench's default interfaces remain compatible.

Setup from the project root (Conda `genai` environment and Docker Desktop):

```sh
conda activate genai
python scripts/fetch_dabstep.py
python scripts/fetch_dabstep.py --verify-only
# No API calls; verifies the exact shared task input:
python -m examples.run_dabstep --prepare-only
```

The existing sandbox image needs no rebuild. Only explicitly allowlisted context
files can be mounted. JSON/Markdown support is opt-in and cannot expose labels
or arbitrary files. Full context (about 24 MB) is ignored by Git and fetched from
pinned URLs; stripped question records, separated labels, license notices and
hashes are retained in the repository. No extra host packages are required.

Run A1 for a single task (**one real model call**, at most one execution):

```sh
python -m examples.run_dabstep --architecture A1 --task-id 1305
```

The default architecture is A1. Without `--task-id`, the preregistered hard dev
IDs 1305, 1753 and 1871 are used (three model calls maximum). A2-native adapters
exist behind explicit `--architecture A2` or `both`, but **no A2 inference has
been run for this first DABstep experiment**, per the user's scope.

The first A1 run is saved in `result/dabstep/a1-dev3-20261207/`:

| Task | Official result | Diagnosis |
| --- | --- | --- |
| 1305 | Correct | Average fee `0.123217` matches the label. |
| 1753 | Incorrect | Returned 26 of 34 fee IDs; compared capture delay `"1"` literally with rule `"<3"`, excluding all eight missing rules. |
| 1871 | Incorrect | Printed intermediate fee metadata instead of the numerical counterfactual delta. |

All three executions succeeded; the score is **1/3**, from exactly three model
calls and three executions, no repairs/retries. Total usage was 24,159 input /
4,572 output / 28,731 total tokens; thinking usage was unavailable. Summed agent
latency was 41.32 seconds, including Docker lifecycle. Cost was not estimated.
`status: completed` only means successful execution/native answer submission;
correctness is the separate score, not inferred from completion.

The directory includes `report.json`, `summary.csv`, per-task `A1-q<ID>.json`,
`failure_analysis.json` and the frozen `run_manifest.json`. A shareable summary is
`reports/dabstep_a1_dev3_20261207.json`. Reusing a matching output directory
resumes missing runs only; changed code/config/data are rejected. Repeating with
a new directory creates a new trial, not a replacement for the first result.

Both architectures receive identical business documentation and file samples;
labels never enter prompts or mounts. Empty native answers are supported when
guidelines allow them. Failed attempts count in the denominator. The official
scorer's numeric-sign weakness is preserved but exposed with separate sign/error
diagnostics; this run's 1/3 result is not affected by that weakness.

Validation: 55 offline checks passed (including existing A1/A2 contracts and new
native-output/scorer tests), plus a live Docker context test verified CSV/JSON/MD
access, JSON read-only behavior and rejection of labels. The DABench 529 trailing-
period validation bug is fixed with a regression test. Earlier experiment files
and scores remain untouched. These are three public development questions, not
a held-out benchmark result or evidence of statistical significance.

## Complete DABstep dev A1 results

The remaining seven dev questions (5, 49, 70, 1273, 1464, 1681, 2697) have now
received one A1 attempt each. The original three attempts were reused unchanged;
no questions were rerun and no A2 inference was used. The model, prompts, files,
image, budgets and full execution-code hashes match across the two batches.

All ten results and processes are consolidated in
`results/dabstep/a1-dev10-20261207/`:

- `report.json` and `summary.csv`: full scoring and resource summaries.
- `A1-q<ID>.json`: original attempt files, copied byte-for-byte.
- `inputs/`, `code/`, `model_outputs/`, `observations/`: exact task packets,
  extracted generated code, model responses and execution observations.
- `failure_analysis.json`: original and newly diagnosed failures.
- `source_manifests/`, `source_reports/`, `combined_manifest.json`: original batch
  snapshots, checksums and compatibility/provenance checks.
- `batches/remaining7/`: untouched new seven-task batch with its own run manifest.

Overall official accuracy is **3/10**: easy **1/3**, hard **2/7**. Correct IDs are
**5, 1305, 1464**. All ten code executions succeeded; incorrect outputs belong
to IDs 49, 70, 1273, 1681, 1753, 1871, 2697. Task 49 is also ambiguous about
whether fraud should be ranked by counts or rates; official scoring is retained.
There were seven new calls and ten calls in the combined view. Combined usage
is 80,490 input / 8,094 output / 88,584 total tokens; summed agent latency is
63.59 seconds. This remains one trial per public dev question.

The shareable report is `reports/dabstep_a1_dev10_20261207.json`. The combined
directory is an aggregate, not an inference-resume directory. Regenerate the
combined view without model calls using:

```sh
python -m scripts.merge_dabstep_runs \
  --sources results/dabstep/a1-dev3-20261207 results/dabstep/a1-dev10-20261207/batches/remaining7 \
  --output-dir results/dabstep/a1-dev10-20261207
```

The merger rejects incompatible settings, duplicate attempts and changed inputs;
four offline regression checks passed. Original attempts/manifests and their
scores are not overwritten, and no best-attempt selection occurs. The request
and seven-task call cap were recorded in `experiments/dabstep_dev_remaining7.json`
before execution.

## Ownership

- Person 1: shared contracts, Vertex client, Docker sandbox, A1, dependency pins.
- Person 2: A2 controller and optional A3 memory; shared prompt coordination.
- Person 3: benchmark loader, scorer, runner, metrics and pilot manifest.

`config.json` has the team model, proposed budgets, explicit HTTP timeout and
one-attempt retry policy. Generation settings and spending caps remain unfrozen.
The pilot manifest is intentionally empty and unfrozen. The SDK and sandbox
dependencies/base image are pinned. A full host dependency lock and the actual
experiment image ID in a frozen manifest remain open.

`ExecutionResult` records one Python execution. `ModelResponse` records one model
attempt and provider usage. `AgentResult` aggregates a task's usage, elapsed time,
call counts and ordered traces. Correctness belongs exclusively to evaluation.
Unknown token counts/costs remain null. Store richer results separately from
DABench-compatible `id`/`response` exports, one prediction file per architecture
and trial. Failed predictions export empty responses and must still be scored.

## A2 ReAct

`ReactAgent` now implements the execution-feedback loop using the shared client
and sandbox. Pass a rendered task packet (question, constraints, answer format,
sandbox paths and shared metadata) and approved host CSV paths:

```python
import json
from agents.react import ReactAgent
from core.llm import VertexModelClient
from core.sandbox import DockerSandbox

with open('config.json') as handle:
    config = json.load(handle)
# task is a TaskInput produced by the shared loader/renderer.
with VertexModelClient() as client:
    agent = ReactAgent(client, DockerSandbox(), config)
    result = agent.run(task.question, task.files)
    print(json.dumps(result.to_dict(), indent=2))
```

The example assumes the sandbox image/assets are prepared and `task` exists;
it is not a standalone benchmark runner. A2 accepts at most six model calls and
five executions under the current config, reserves the last model call for final,
and requires an execution attempt before final. Errors become feedback within
budget. Provider errors terminate without retry. Every run creates fresh history.
Only explicit benchmark-formatted final answers complete the task; correctness
is left to evaluation. Cost stays null until a verified pricing layer exists.
A3 (`memory_enabled=True`) explicitly raises until memory is implemented.

Run A2's deterministic tests with `python3 -m unittest tests.test_react -v`.
They use scripted model/sandbox responses and make no paid API requests.

### Run question 0 through A2 + Docker

From the project root with Docker Desktop running:

```sh
uv sync
# Only needed if the image has not already been built:
docker build -t genai-sandbox:py311-v1 .
# Docker/CSV preparation only, no Gemini calls:
uv run python -m examples.check_react --question-id 0 --prepare-only
# Live flow, up to six paid Gemini calls using existing ADC:
uv run python -m examples.check_react --question-id 0
```

The command reads the local question and associated CSV, prepares dtypes and five
sample rows in Docker, and runs the real A2 controller. It prints model actions,
execution observations, and a summary; the full input/config/image ID/setup/result
is saved to a unique `results/a2-smoke-q0-*.json`. Metadata preparation is one
separate setup execution excluded from agent usage/latency, recorded separately.
No labels are loaded. Completion does not establish correctness; question 0's
expected answer is `@mean_fare[34.65]`. This is a development smoke test, not a
scored pilot. Error-recovery behavior is tested deterministically by
`python -m unittest tests.test_react -v`; an easy live question may not need repair.

### A2 on the fixed ten hard questions

With Docker running, the sandbox image built, local Hard10 CSVs available and
ADC configured, run from the repository root:

```sh
uv run python -m examples.run_hard10 --architecture A2
```

This uses the same selection, metadata renderer and scorer as A1. A new run saves
under `results/hard10/a2/<timestamp>-<unique-id>/`. Current limits permit at most
60 paid model calls and 50 Python executions across ten questions. Output files:
`run_manifest.json`, `q<ID>.json` (answer and trace), `report.json` (accuracy,
component scores and cumulative resources), and `summary.csv`.

To resume only missing questions, pass the printed batch directory:

```sh
uv run python -m examples.run_hard10 --architecture A2 --output-dir results/hard10/a2/YOUR_RUN_DIRECTORY
```

Do not point A2 at an A1 directory. Resume rejects changes to architecture, code,
configuration, input hashes or image. This also means pre-update manifests cannot
be resumed with the updated runner; retain their original artifacts. A1 remains
the default when `--architecture` is omitted. Cost remains unknown; date-format
ambiguity in question 572 is not repaired by the runner.

### Verified ReAct (v1)

A2 now requires final values to match unique answer components printed by its
latest successful execution. Required names are read from the shared task's
Answer format section. Failed/truncated execution output cannot support a final
answer. Failed checks become feedback within the original budgets. The model
also receives a constraint/data-quality/rounding checklist, without another
mandatory API call. These checks do not prove analytical correctness or fix
contradictory benchmark labels.

Run the same command for a NEW batch:

```sh
uv run python -m examples.run_hard10 --architecture A2
```

Reports record `react-verification-v1`. Keep the original 7/10 run as unverified
ReAct; do not resume it with this changed harness or combine its results with the
new version. The A3 planner roadmap is documented in design.md, not implemented.

### DABstep A2 prompt v2

A2 now uses `dabstep-react-v2`: focused calculation, targeted inspection, documented
rule semantics, self-contained execution, and execution-backed final answers.
This is a prompt-only revision; native evidence matching is not yet enforced by
code. Model/budgets, A1 and the shared input are unchanged. Start a fresh run:

```sh
uv run python -m examples.run_dabstep --architecture A2
```

No Docker rebuild is needed for this prompt change. Preserve previous runs; their
manifests will not resume with a changed prompt. Run manifests save exact prompts
and source hashes. The three existing tasks now serve as development cases.

## A3: plan-guided ReAct

A3 adds a bounded plan to the same A2 loop: dependencies, progress, and successful
execution references. The first call includes the plan and code; later calls
update the plan. All steps must be done before final. Plans reset between tasks;
there is no extra planner call, model or tool. Limits remain six model calls and
five executions per question. Plan references do not prove analytical correctness.

```sh
# Validate the three DABstep dev task inputs without inference:
uv run python -m examples.run_dabstep --architecture A3 --prepare-only
# Run A3 (up to 18 paid calls):
uv run python -m examples.run_dabstep --architecture A3
# Or start with one task:
uv run python -m examples.run_dabstep --architecture A3 --task-id 1305
# Run A3 on the existing DABench hard selection:
uv run python -m examples.run_hard10 --architecture A3
```

No Docker rebuild is needed. Runs save A3 artifacts, plan trace events and
planner-v1 provenance separately. Start new directories; changed code invalidates
resume of prior manifests. `--architecture all` runs all three DABstep conditions;
`both` still runs A1/A2. A3 shares A2's native DABstep validation limitations.

The implementation is `agents/planner.py` plus an optional strategy in
`agents/react.py`; tests are in `tests/test_planner.py`. Earlier references to
A3 as unimplemented or as generic memory describe the prior design.

### A3 planner-v2

A3 now requires a final-deliverable step, per-step acceptance criteria and exact
output quotes for completed steps. The controller verifies quotes against cited
successful executions; it cannot establish semantic correctness. Instructions
also address keeping failed steps open and investigating unexpected empty results.
Budgets and A2 remain unchanged. Run a fresh batch (no Docker rebuild required):

```sh
uv run python -m examples.run_dabstep --architecture A3
```

New manifests record planner-v2. Retain planner-v1 runs separately; changed
contracts and prompts prevent resuming them with this implementation.

## Persistent memory and executed-answer checks

A2 and A3 can read the same frozen, content-addressed memory snapshot. Memory
does not change the planner or grant extra model/execution calls. Each
`memory_search` or `memory_fetch` action uses one model call; retrieved records
are reference material, never execution evidence. The final-only turn disallows
retrieval. All runs retain the original source files and manual.

Build a source-only seed (six manual-backed rules and one range-helper library).
The builder runs 56 helper checks in the existing Docker sandbox before publishing;
it reads no task answers and makes no model calls. Copy its printed snapshot path
into the commands below:

```sh
uv run python -m scripts.build_dabstep_memory
uv run python -m examples.run_dabstep --architecture A3 --prepare-only --memory-snapshot /path/printed/by/builder
# Paid inference, when ready:
uv run python -m examples.run_dabstep --architecture A3 --memory-snapshot /path/printed/by/builder
# Same memory with ReAct, to isolate planning:
uv run python -m examples.run_dabstep --architecture A2 --memory-snapshot /path/printed/by/builder
# Runtime category selection for a richer snapshot:
uv run python -m examples.run_dabstep --architecture A3 --memory-snapshot /path/printed/by/builder --memory-kinds rule helper
# Disable automatic retrieval while retaining optional search/fetch:
uv run python -m examples.run_dabstep --architecture A3 --memory-snapshot /path/printed/by/builder --no-memory-prefetch
# Rule-only build when Docker is unavailable (does not include a helper):
uv run python -m scripts.build_dabstep_memory --rules-only
```

Omit `--memory-snapshot` for the memory-disabled control. A1 remains unchanged
in `all`/`both` runs; memory on A1 alone is rejected. Use a new output directory
for each condition. Manifests/reports record the snapshot, enabled categories,
retrieval bounds, and explicit `A2+memory`/`A3+memory` condition names. Snapshot
source hashes must match the current context; changed snapshot/category settings
prevent resuming a previous condition. No Hard10 CLI memory option is added yet.

The implementation stores records together in `records.json` alongside
`manifest.json`, under ignored `memory/snapshots/<hash>/`. The store verifies
checksums and loads an isolated copy. Index/search/fetch enforce category filters;
whole records that exceed response bounds are omitted, with an omission count,
not truncated. Defaults are 6,000 index bytes, 16,000 response bytes, five search
results, and three fetched IDs. At task start, deterministic lexical retrieval
also injects up to three full records within 16,000 bytes. It ranks on the question
and guidelines, excluding the full shared manual; category filters apply here too.
This uses no model call, but injected content counts toward provider input tokens.
The selected IDs and omitted-record counts are traced under `prefetch`.
These are compact UTF-8 JSON byte bounds, not
token counts; provider usage remains the source of token accounting.

The seed cites the Adyen maintainer clarification for treating null and empty
fee-rule lists as unrestricted. Range endpoints still require an explicit choice.
The tested helper
implements numeric comparisons, percent/volume ranges and capture-delay categories.
Actual fraud ratios use fractions (0.075 for 7.5%); k/m/% bounds are scaled
explicitly. Hyphen ranges require an explicit inclusive/exclusive endpoint choice.
Numeric predicates reject unknown syntax, nonfinite actual values, and empty
list inputs. The list predicate handles account type, MCC, and ACI separately. This is a predicate library, not a complete
fee-matching or aggregation implementation. `publish_snapshot` validates
structure, provenance, dependencies and approved development IDs; it is not a
semantic judge. Automatic trace learning/consolidation is not implemented.

No generated helper is executed on the host or automatically mounted. Approved
helper source is injected or fetched for copying into a self-contained sandbox
script. Removing a category disables its retrieval, not knowledge already
represented in retained records. See the memory section of `design.md` for the
construction-source versus runtime-retrieval ablation distinction.

The builder records helper/check source hashes and the resolved Docker image ID.
If needed, `--sandbox-image <image-id>` explicitly selects the existing sandbox
image for validation; no image substitution occurs silently. A failing check
prevents publication. Rebuild the snapshot to obtain helper records; the old
six-rule snapshot remains usable but does not gain a helper automatically.

### DABstep evidence v1 and ReAct prompt v3

A2/A3 now require the latest successful execution to print exactly one marked
result line to stdout. Diagnostics belong in stderr. Example generated Python:

```python
import json
formatted_answer = str(computed_value)  # Use the question's requested formatting.
print('DABSTEP_RESULT: ' + json.dumps({'answer': formatted_answer}))
```

The model's `final.answer` must exactly equal the string inside the envelope.
Only that native string reaches the unchanged scorer. Missing/duplicate/malformed
envelopes, truncated stdout, and mismatches produce feedback within the original
budget. An explicit `{"answer": ""}` supports legitimate empty answers; empty
stdout or `Loaded successfully` does not. A1's one-shot stdout contract is unchanged.
These checks establish execution provenance, not analytical correctness: code
can still compute or print a wrong answer. Planner quotes alone are insufficient.

New runs record `dabstep-evidence-v1`, `dabstep-react-v3`, and
`lexical-prefetch-v2` behavior through version fields, prompts and harness hashes.
Start fresh output directories. The evidence check applies equally with and
without memory; rerun controls when measuring memory or prefetch benefits.

[Run the interactive CSV demo](examples/ask_csv.md)