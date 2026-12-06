# Design Doc: Data Analysis Agent Architecture Comparison

## Context and scope [tbd]

Single-shot analytical code can fail because of schema assumptions, runtime errors, or incorrect analytical logic. Iterative agents can use execution feedback to recover, while structured working memory may help preserve intermediate findings and pending work. Both add resource overhead.

We will compare three architectures on natural-language questions over CSV data, using InfiAgent-DABench's existing dataset and evaluation logic. The project contributes the controlled harness, a lightweight memory implementation, and the experimental analysis, not a new benchmark or a claim to have invented ReAct.

Research questions [tbd]: **Does execution feedback improve accuracy? Does explicit working memory improve on raw interaction history? Which task types benefit, and at what token, latency, execution, and monetary cost?**

Remote `https://github.com/IrisRXu/genai.git`. The configured GCP project was `genai-516923`.

## Goals and non-goals

Goals: deliver a reproducible MVP and pilot results for December 7, 2026; isolate iteration and structured-memory effects; reuse benchmark assets; expose failures and resource costs; enable three teammates to work in parallel.

Non-goals: implement the full InfiAgent framework, train models, deploy a production service, add a frontend, build persistent memory, or evaluate multiple model families in the initial experiment.

## The actual design

### Roles and flow

1. **Benchmark loader:** constructs a task from the question, constraints, answer format, and associated CSV. It supplies deterministic schema/sample metadata without labels.
2. **Agent:** runs A1, A2, or A3 through the same interface and shared Vertex client.
3. **Sandbox:** executes generated Python with identical libraries and limits, returning bounded stdout/stderr and execution status.
4. **Runner:** enforces budgets, captures attempts and resource usage, and saves a result even when an agent fails.
5. **Evaluator and reporter:** join predictions with labels after execution, calculate correctness, and aggregate paired comparisons.

```mermaid
flowchart LR
    Q[DABench questions and CSVs] --> R[Experiment runner]
    R --> A1[A1: one-shot code]
    R --> A2[A2: ReAct history]
    R --> A3[A3: ReAct history and memory]
    A1 --> V[Shared Vertex client]
    A2 --> V
    A3 --> V
    A1 --> S[Shared Python sandbox]
    A2 <--> S
    A3 <--> S
    A1 --> O[Results and traces]
    A2 --> O
    A3 --> O
    O --> E[Deterministic evaluator]
    L[Labels: evaluator only] --> E
    E --> P[Metrics and presentation charts]
```

**A1:** one model call generates code; one execution prints the final answer. Execution failures or invalid output are recorded without another model call.

**A2:** a shared controller accepts `execute(code)` or `final(answer)` actions. Execution observations enter raw history before the next call. Proposed starting limits are six model calls and five executions; the sixth call is answer-only. Invalid model output consumes a call, and exhaustion without a valid final answer is a recorded failure. The model receives no correctness feedback from labels.

**A3:** the A2 controller additionally accepts a bounded structured memory snapshot on each model response. Fields are objective, assumptions, schema facts, findings with observation references, completed subtasks, pending subtasks, and errors/attempted fixes. The next call receives the latest valid snapshot alongside the same raw history policy as A2. Invalid memory updates retain the prior snapshot and generate a logged validation event. Memory updates have no separate model call, but their tokens count toward A3's cost. Fix the memory size bound before the pilot.

For all architectures, use `google-genai` with Vertex AI, ADC, project `genai-516923`. Freeze supported temperature, output-token limit, and thinking settings after a smoke test; do not invent unsupported model options or silently substitute a different model.

### Interfaces and failures

```text
run(question: str, files: list[str]) -> AgentResult
generate(messages, response_schema, settings) -> ModelResponse
execute(code, task_files, timeout_seconds) -> ExecutionResult
score(question_id, answer, label) -> ScoreResult
```

`AgentResult` contains answer, completion status, cumulative usage, end-to-end latency, model calls, execution calls, and trace references. `ModelResponse` preserves raw usage metadata, returned model identity when available, request latency, and error details. `ExecutionResult` contains stdout, stderr, exit code, timeout status, and duration. `ScoreResult` holds component correctness and whole-question correctness; it is not supplied to the agent.

Use a fresh Python process per execution and no implicit variable persistence. Code must reload the CSV and reproduce required intermediate calculations. For the MVP, do not persist generated artifacts between executions; A3 stores analytical findings rather than Python objects. This keeps runtime state identical across architectures.

The sandbox uses pinned Python, pandas, NumPy, and SciPy in Docker. Mount only the current task's CSV files read-only, use a read-only container filesystem with a temporary writable directory, disable networking, run as a non-root user, drop capabilities, and set memory/CPU/process limits. Enforce a proposed 30-second timeout and remove containers after completion or failure. Bound captured output identically across conditions. Never fall back silently to unrestricted host subprocess execution.

Record model errors, action-parse failures, execution errors, timeouts, budget exhaustion, and answer-format failures separately. Transient API retries use one shared bounded policy and are logged as attempts, including their latency and available usage. A1 must not acquire a successful second generation for answer repair. Do not automatically retry entire failed tasks and keep only the best result.

### Storage and observability

Keep one append-only result per architecture/question/trial/attempt, with a manifest identifying benchmark revision, dataset hashes, selected IDs, difficulty, model/settings, prompts, dependency/image versions, run order, and budgets. Resume only missing runs under the same manifest; preserve earlier attempts.

Each trace records model actions and brief summaries, generated code, observations, validation errors, memory snapshots for A3, termination reason, and timestamps. Do not require or expose private model chain-of-thought. Store raw run artifacts in ignored `results/`; commit aggregate results and selected reviewed traces when ready. Keep ADC files and credentials outside the repository and sandbox.

Proposed file structure:

```text
genai/
├── spec.md
├── design.md
├── README.md
├── pyproject.toml
├── .gitignore
├── config.json
├── Dockerfile
├── core/
│   ├── schemas.py
│   ├── llm.py
│   └── sandbox.py
├── agents/
│   ├── baseline.py
│   ├── react.py          # One loop for A2 and A3
│   ├── memory.py
│   └── prompts.py
├── evaluation/
│   ├── dataset.py
│   ├── evaluator.py
│   ├── runner.py
│   └── metrics.py
├── vendor/dabench/       # Pinned scoring code and attribution
├── data/dabench/         # Benchmark assets; labels never sent to agents
├── experiments/pilot.json
├── results/
└── tests/
    ├── test_contracts.py
    ├── test_evaluator.py
    └── test_sandbox.py
```

### Evaluation

The inspected upstream files contain 257 questions and 257 labels, with 82 easy, 87 medium, and 88 hard questions. Treat the pinned files as authoritative rather than older README counts. Select five eligible questions per upstream level across multiple datasets and analytical concepts. Exclude machine-learning tasks and review ambiguous constraints before any agent runs. Freeze IDs and reasons in `experiments/pilot.json`; exact IDs remain to be selected. Predefine a 12-question core with four per level, then three extensions. Use separate questions for development smoke tests.

Reuse `extract_format` and `is_equal` from the upstream evaluator. Answers use `@answer_name[value]`; equality is exact text equality or absolute numeric difference below `1e-6`. Follow each question's rounding requirements. Do not add fuzzy matching or an LLM judge. The adapter ensures every selected ID produces a scoring record: upstream skips empty/missing responses, so correct the denominator behavior without changing answer comparison rules. Test parity on populated responses and explicit failure counting on missing responses.

Primary metric: whole-question accuracy, requiring all labeled components to be correct. Also report component accuracy and mean per-question component credit. Report completion and execution success separately, with explicit denominators. Define execution recovery as a task with an execution error followed by a successful execution; report whether the final answer was correct separately. If no task had an execution error, recovery is not applicable.

Measure input, output, thinking, and total tokens from provider metadata, preserving missing values. Price usage with dated official rates for the exact model and applicable billing categories; do not assume total tokens equal billable tokens or double-count thinking tokens. Estimated model cost excludes local infrastructure costs and is not an invoice reconciliation. Include failed runs in resource summaries and show usage coverage when metadata is missing.

Run one trial per question/architecture for the pilot, sequentially with a fixed rotation of architecture order across questions. Include sandbox startup in end-to-end latency consistently and record model latency separately. Present counts and denominators, overall and difficulty-level accuracy, average usage/cost/latency/execution calls, and one paired trace case study. A2 versus A3 tests added memory under equal call limits, not equal token or dollar budgets. Small-sample results may show no benefit from memory and do not establish statistical significance.

### Implementation tasks and ownership

| Owner | Tasks and files | Presentation responsibility |
| --- | --- | --- |
| Person 1: infrastructure and baseline | Initialize dependencies/configuration; own shared schemas, Vertex client, usage tracking, Docker sandbox, A1, setup instructions, and infrastructure tests | Motivation, research questions, baseline, experimental controls |
| Person 2: iteration and memory | Implement shared ReAct loop, structured actions, budgets, error feedback, A3 memory, prompts, controller tests, and demo traces; develop against mocked infrastructure initially | Architecture, memory mechanism, demonstration |
| Person 3: benchmark and evaluation | Pin/download benchmark assets and scorer; select pilot IDs; implement loader, scoring adapter, runner, resume behavior, metrics/charts, evaluator tests, and failure analysis | Benchmark, methodology, results, limitations |

All three agree on interface fixtures before parallel work. Person 1 owns edits to shared contracts; communicate changes before integration. Person 2 owns both iterative variants to prevent controller divergence. Person 3 owns the manifest and evaluation rules so scoring stays independent of agent implementation.

- [ ] **Phase 0 — 20–30 minutes:** confirm contracts, Docker availability, generation settings, memory bound, call/time/spending caps, and result fixtures.
- [ ] **Phase 1 — approximately 2 hours:** implement the three workstreams in parallel, with mock responses and small contract checks.
- [ ] **Phase 2 — 30–45 minutes:** integrate on two non-pilot questions; verify A1 call count, A2 correction, A3 memory injection/reset, scoring, sandbox controls, and usage logging.
- [ ] **Phase 3 — approximately 45–90 minutes:** freeze the manifest; complete the 12-question core across all architectures, then extend to 15 if time permits. Actual duration depends on inference latency and retries.
- [ ] **Phase 4 — 45–60 minutes:** produce the results table, accuracy/resource charts, one comparative trace, a reproducible demo command, and a recorded or trace-based backup.

## Alternatives considered

- **Reuse all of InfiAgent:** provides orchestration, but adds framework dependencies and execution behavior that would complicate experimental control. Reuse its benchmark and scoring components instead.
- **Reuse its Docker tool unchanged:** the inspected implementation appends code between calls, mounts uploaded files read-write, and does not disable networking in its container calls. A small explicit wrapper better matches the shared execution contract.
- **Separate implementations of A2 and A3:** easy to divide initially, but risks different loops and termination rules. Use one controller with optional memory.
- **Replace A3 history with memory summaries:** may reduce context cost, but confounds memory with history compression. Defer this ablation.
- **Separate memory model or LLM answer reformatter:** adds calls and potential model differences. Update memory in existing calls and require benchmark formatting directly.
- **Persistent Python kernels:** convenient for intermediate state but introduces additional lifecycle complexity. Use independent executions for the MVP.

## Cross-cutting concerns

Keep labels outside model context and the execution environment. Pin benchmark assets and retain code/data license notices. Verify prices before populating cost estimates. Docker isolation reduces exposure but is not a formal security guarantee. Inspect ambiguous benchmark cases before running, rather than changing scoring after results are visible.

The principal delivery risks are Docker availability, unsupported generation options, strict answer formatting, unavailable usage metadata, and integration drift. Resolve these with early end-to-end smoke tests and shared fixtures. Keep all failures in the experiment record. Conclusions apply to the selected questions and model, with broader coverage and repeated trials left for the final evaluation.

Implementation references:

- [InfiAgent benchmark assets](https://github.com/InfiAgent/InfiAgent/tree/main/examples/DA-Agent/data)
- [Official closed-form evaluator](https://github.com/InfiAgent/InfiAgent/blob/main/examples/DA-Agent/eval_closed_form.py)
- [Upstream LLM reformatter](https://github.com/InfiAgent/InfiAgent/blob/main/examples/DA-Agent/reformat.py)
- [Upstream Docker tool](https://github.com/InfiAgent/InfiAgent/blob/main/pipeline/src/infiagent/tools/code_tool_docker.py)
- [Project README and license declarations](https://github.com/InfiAgent/InfiAgent/blob/main/README.md)
