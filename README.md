# Data analysis agent comparison

Starter scaffold for A1 (single-shot), A2 (ReAct), and A3 (ReAct + memory).
See [design.md](design.md) and [spec.md](spec.md) for decisions and scope.

## Starter checks

Python 3.11+; no third-party dependencies needed for these checks:

```sh
python3 -m unittest discover -s tests -v
```

`core/schemas.py` defines the shared contracts and strict model-action parser.
`agents/prompts.py` renders identical benchmark context without labels.
`core/llm.py` includes the shared `ModelClient` protocol and its concrete
`VertexModelClient` implementation. `core/sandbox.py` implements `DockerSandbox`
behind the shared `Sandbox` protocol. Agent runs still deliberately raise
`NotImplementedError`, and evaluation modules remain unimplemented. Standalone
checks can call Gemini or run handwritten code in Docker; the complete agent
pipeline is not yet implemented.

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

Run question 0 using handwritten Python, with **no Gemini call**:

```sh
python -m examples.check_sandbox
```

Expected stdout inside the result is `@mean_fare[34.65]`. The command prints the
actual immutable image ID and serialized `ExecutionResult`. To call from agents:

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
