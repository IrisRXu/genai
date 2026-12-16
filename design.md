# Design Doc: Data Analysis Agent Architecture Comparison

**Current scope:** the opening sections preserve the original DABench MVP design.
The decision log records subsequent DABstep and planner work. The
[shared persistent memory design](#shared-persistent-memory-design--december-6-2026)
below extends that work and supersedes the original exclusion of persistent
memory. Its initial runtime foundation is implemented as memory-v1; offline
learning and the remaining architecture are still proposed. Existing runner
labels remain A1 one-shot, A2 ReAct, and A3 plan-guided ReAct; they are not the
same labels as the submitted proposal's three architectures.

## Context and scope

Single-shot analytical code can fail because of schema assumptions, runtime errors, or incorrect analytical logic. Iterative agents can use execution feedback to recover, while structured working memory may help preserve intermediate findings and pending work. Both add resource overhead.

We will compare three architectures on natural-language questions over CSV data, using InfiAgent-DABench's existing dataset and evaluation logic. The project contributes the controlled harness, a lightweight memory implementation, and the experimental analysis, not a new benchmark or a claim to have invented ReAct.

Research questions: **Does execution feedback improve accuracy? Does explicit working memory improve on raw interaction history? Which task types benefit, and at what token, latency, execution, and monetary cost?**

GCP project id: `genai-516923`
Model: `gemini-3.5-flash-lite`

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


## Decision log and pre-split handoff — December 6, 2026

Status meanings: **confirmed** follows the user's scope; **documented design** carries forward the existing design; **proposed** is a concrete default for team agreement, not an already-run configuration. Update this section and corresponding spec requirements whenever a choice changes. Record date, rationale, owner, and affected experiment manifests; never silently change a running pilot.

| Decision | Status | Choice / remaining action |
| --- | --- | --- |
| Architectural comparison | Confirmed | A1 one-shot, A2 execution-feedback ReAct, A3 structured memory; same Gemini, sandbox, questions and metrics. |
| InfiAgent reuse | Confirmed | Benchmark assets and evaluation primitives; independent orchestration. Reinspection confirms missing responses are skipped upstream and the Docker tool appends code between executions. |
| GCP configuration | Model confirmed by user | Project `genai-516923`, `global`, ADC; use `gemini-3.5-flash-lite`, confirmed December 6. Verify shared generation settings with a smoke test. Do not repeat the earlier chat's model-lifecycle claims without verification. |
| A2/A3 implementation | Documented design | One controller; A3 adds memory to full history, with no separate memory call. |
| Sandbox state | Documented design | Fresh Python process per execution; no variables or generated files survive between calls. Both controllers must tell the model to reload its inputs. |
| Budgets | Proposed | A1: one request, one execution maximum. A2/A3: six requests, five executions maximum; request six is final-only. Thirty seconds per execution. |
| Input context | Proposed | One shared renderer: verbatim question, constraints, required answer names/format, `/data/<file_name>` paths, column names, inferred dtypes, and first five rows. Produce metadata once with pinned parsing rules, and reuse identical bytes across architectures. No analytical summaries or labels. |
| Action protocol | Proposed | JSON `{"action":"execute","code":"..."}` or `{"action":"final","answer":"@name[value]"}`; A1 accepts only execute. Shared validation; no prose/code-fence guessing. A3 adds a validated optional memory field. |
| Final answer | Proposed | A1 scores stdout only after successful execution; failed execution has no valid answer. A2/A3 score the explicit final answer, require at least one execution attempt, and never auto-promote the last stdout on budget exhaustion. All use the same benchmark parser. |
| Feedback and parsing | Proposed | Preserve ordered actions and bounded stdout/stderr/status in A2/A3 history. Bound each stdout and stderr to 8,000 characters with an explicit truncation marker. Invalid actions consume a request; A2/A3 can correct them within budget, A1 fails. |
| Model settings and retries | Open before integration | Freeze supported temperature, output limit, thinking settings, SDK version, request timeout, and retry policy centrally. Recommended pilot policy: disable automatic SDK retries so one request means one attempt; log provider errors as failures. Do not mix that policy with the earlier optional retry design. |
| Pilot and scoring | Documented design / IDs open | Twelve core questions plus three extensions, same IDs for every agent. Whole-question accuracy primary; retain component metrics and every failed run. Evaluation owner pins revision and chooses eligible IDs before scored runs. |
| Memory bound | Proposed before A3 | Latest snapshot at most 4,000 serialized characters; preserve previous valid snapshot on invalid updates. Count all memory tokens. |
| Cost and deadlines | Open before scored runs | Name the run operator, verify model prices/billing categories, set spend and task-wall-time caps, and establish a results freeze time before the presentation. |

### Minimum shared contract before separate A1/A2 implementation

Keep `run(question: str, files: list[str]) -> AgentResult` for the MVP. Here `question` means the complete rendered task packet, not just the benchmark's question field. `files` are approved host paths resolved to the sandbox paths shown in that packet. Inject the shared model client, sandbox and immutable configuration into each agent at construction. The runner owns benchmark IDs and labels; neither belongs in the agent prompt unless the ID is used solely for tracing.

Agree on these fixtures in `core/schemas.py` before either agent implementation:

- `ModelResponse`: text/parsed action, raw provider usage, request duration, requested/returned model identifier, and error. Missing token counts stay null.
- `ExecutionResult`: stdout, stderr, exit code, timeout flag, duration and truncation flags. Execution attempts count even when they time out.
- `AgentResult`: answer (nullable), status (`completed`, `model_error`, `invalid_action`, `execution_error`, `timeout`, `budget_exhausted`, `invalid_answer`), cumulative token fields, model requests, execution calls, end-to-end duration, and trace. Status describes terminal completion; correctness is evaluator-owned. Recoverable intermediate errors remain in the trace.
- One successful fixture, one execution-error fixture, and one malformed-action fixture. Use the same fixtures for A1, A2 and runner development. No teammate implements a private model client, sandbox or scorer.

Shared prompt instructions cover data paths, library availability, fresh-process semantics, benchmark constraints and final formatting. Architecture-specific instructions cover only the one-shot versus iterative protocol and A3 memory. A2's first action should be execute; later calls may execute or finish. Additional calls intentionally introduce more compute as well as feedback, so A1-versus-A2 results measure the architecture-plus-budget effect, not a compute-matched causal estimate of feedback alone.

### Minimal implementation order and boundaries

1. **Together, 20–30 minutes:** approve the proposed contract and examples; freeze model settings, failure policy and ownership. Create only shared schemas/config and fixtures first.
2. **Teammate 1:** `core/{schemas,llm,sandbox}.py`, Docker/dependency setup, and `agents/baseline.py`. Build a thin usable client/sandbox early; A1 itself should stay small.
3. **Teammate 2:** `agents/{react,memory,prompts}.py`; implement A2 against the fixtures, then add A3 as an optional memory strategy after A2 integrates. Keep prompt changes coordinated with teammate 1.
4. **Teammate 3:** `evaluation/{dataset,evaluator,runner,metrics}.py`, pinned upstream assets, and `experiments/pilot.json`; exercise runner/scorer using fake AgentResults while infrastructure is built.
5. **Integrate before expanding:** one non-pilot question through A1/A2 and scoring, then A3; verify error recovery with a deterministic fixture. Freeze the manifest and complete the core across all three before optional extensions.

Use the file tree above; do not add a web service, framework or persistent storage. Names remain unassigned. Shared contracts have one owner (teammate 1); changes require notifying the other two. If A3 misses the presentation cutoff, report A1/A2 explicitly as an incomplete pilot rather than calling the three-architecture MVP complete.


### DABench compatibility boundary — December 6, 2026

The user confirmed `gemini-3.5-flash-lite`. Recommended contract boundary: reuse DA-Agent's benchmark records and prediction export format; keep our execution/action/result contracts independent of its agent framework.

- Load `data/da-dev-questions.jsonl` without renaming its fields: `id`, `question`, `concepts`, `constraints`, `format`, `file_name`, `level`. Retain IDs and selection metadata in the runner. Render `question`, `constraints`, `format`, and the resolved sandbox CSV path into the common task packet, with the same proposed metadata/sample for every architecture. Preserve the structured source record even though the current agent interface accepts rendered text.
- Resolve `file_name` against `data/da-dev-tables/`; mount only the associated CSV read-only. These are upstream paths; our local copy can live under `data/dabench/`.
- Load `data/da-dev-labels.jsonl` separately for scoring, joining by `id`. `common_answers` never enters prompts, dataset metadata, or sandbox mounts.
- Export one JSONL predictions file per architecture/trial with exactly the compatible fields `{"id": 0, "response": "@answer_name[value]"}`. Keep richer AgentResults and traces in separate run artifacts linked by run/architecture/trial/question ID. Emit an empty response for a failed prediction, while our scoring adapter explicitly counts that question as incorrect rather than inheriting upstream's omission.
- Do not adopt upstream `pipeline/activities/eval.py` as our runner: our runner controls Gemini calls, shared budgets, metrics and A1/A2/A3 dispatch. Reference its integration only as needed.
- Do not use API-based `reformat.py` in the scored pilot. It adds inference and possible answer changes outside the agent's budget, especially violating A1's one-call baseline. Require benchmark formatting directly and use the same deterministic extraction for all architectures.

This reuses the benchmark's external input/output contract without coupling our internal `execute`/`final`, `ExecutionResult`, or `AgentResult` schemas to InfiAgent orchestration. Those internal schemas remain the proposals above until team agreement.

### Starter scaffold implemented — December 6, 2026

Added the agreed package layout and standard-library dataclass contracts in
`core/schemas.py`, plus strict A1/A2 JSON action parsing and common task rendering.
No third-party dependency is required to import or test the starter contracts.
`ModelClient`, `Sandbox`, and `Agent` are structural protocols; A1 and A2/A3 run
methods deliberately raise `NotImplementedError` until implemented. Runtime
validation of model actions happens in `parse_action`; dataclass type annotations
alone are not runtime validation of benchmark/provider data.

Token usage is nested under `usage` in ModelResponse and AgentResult; execution
counts use `execution_calls`. Aggregation preserves an unknown field if any
attempt lacks it. AgentResult exports upstream-compatible predictions, with empty
responses for failures. The scoring adapter still needs implementation to retain
those failures. A3 memory validation, dependency/image pins, Dockerfile, provider
client, sandbox, benchmark assets and evaluation remain implementation tasks.
`config.json` and the pilot manifest explicitly remain unfrozen. Contract tests
cover malformed actions, missing usage, failure exports and shared task rendering.

### A2 implemented — December 6, 2026

`agents/react.py` now provides the bounded A2 controller against the existing
Vertex client and Docker sandbox interfaces. It deep-copies configuration, keeps
all history/counters local to a run, and supplies a JSON action schema restricted
to the actions allowed on each turn. The first valid action must execute; the
last available model call is final-only, as are turns after execution exhaustion.
Malformed actions and premature final answers consume calls and receive feedback.
Execution failures/timeouts are recoverable observations. Provider errors terminate
as `model_error` without retries. If no execution occurs before the final-only
turn, the controller stops with `budget_exhausted` rather than spending a call on
an ineligible final answer.

Final-answer validation checks for at least one nonempty benchmark-formatted
component; required names, values and correctness remain evaluator responsibilities.
A final answer after an execution failure is allowed (an attempt is required, not
success); traces preserve that failure independently from completion. Last-turn
malformed JSON yields `invalid_action`, malformed final formatting yields
`invalid_answer`, and absence of an allowed final action yields `budget_exhausted`.
No last-stdout fallback is used. All model-attempt usage, including unknown usage
on failures, is aggregated; latency covers the full run, and per-call responses,
bounded execution observations, validation events and termination are traced.
Estimated cost remains unknown until pricing is integrated.

A2 tests cover error recovery, history/reset, early finals, malformed actions,
call/execution limits, output bounds, model failures and unknown usage. A3 is still
unimplemented and explicitly rejects `memory_enabled=True`. No live Gemini A2
benchmark run was performed during this implementation.

### A2 live smoke-test entry point

`examples/check_react.py --question-id 0` connects the local benchmark question,
shared renderer, Vertex client and Docker sandbox. `--prepare-only` validates
CSV metadata preparation without inference. Metadata uses the pinned sandbox
pandas environment and is saved separately from agent execution accounting.
Runs save unique result artifacts including input/config/image and full trace;
labels are never loaded. This helper does not replace the pending scored runner
or evaluator, and adding it does not imply live A2 validation has passed.

### Hard10 baseline clarification and A3 discussion

The user reports A1 achieved 7/10 (70%) on the frozen selection in
`experiments/hard10.json`, with incorrect IDs 178, 572, 662. This supersedes the
previous conversational 9/10 estimate for this batch. The report is user-supplied;
A1 per-question execution artifacts were not present in this checkout during
review, so individual failure causes remain unverified.

Inspection of local questions/labels reveals a specification conflict for 572:
the requested date format is YYYY-MM, while the label is 2018-01-26. ID 178 has
comma-separated multi-value labels compared as exact strings by the upstream
scorer (numeric tolerance only applies to scalar-convertible strings). ID 662
explicitly requests Python statistics functions. Audit actual code, stdout and
component scores before attributing failures to planning, memory, or verification.
Retain the official 7/10 result and frozen selection; any ambiguity/format analysis
must be separately identified and applied consistently to all architectures.

Plan-guided ReAct is under discussion as an alternative A3 to structured working
memory; no replacement has been adopted. Select the intervention based on observed
failure modes, and do not provide these label-derived case details to agent prompts.

### A2 Hard10 runner support

`examples/run_hard10.py --architecture A2` reuses the frozen ten-question selection,
shared metadata renderer and unchanged scorer. It records A2's effective budgets
and dynamic action schemas in a separate manifest; it does not mutate the A1
selection file. Results default to architecture-specific directories. Resume
requires identical manifest and artifacts from the same architecture, preventing
A1 results being reused as A2. Offline tests cover A2 dispatch, aggregation,
resume without inference, and rejection of mixed-architecture reuse. No live
A2 batch was executed as part of this runner change.

### A2 Hard10 observed result and trace audit

Run `results/hard10/a2/20261207T022610Z-403687b99cee450ab7898ee6c5b283fc`
scored 7/10 with the same incorrect IDs as the reported A1 batch: 178, 572, 662.
It used 24 model calls, 14 executions, 47,577 reported tokens and 39.95 seconds
summed agent latency. Thinking-token usage and cost remain unknown.

Trace inspection confirms 178 computed matching numeric values but emitted
`0.0, 1.0, 0.0629` instead of the exact-string label `0.00, 1.00, 0.0629`.
572 found the correct full date in its execution output and deliberately rendered
YYYY-MM as requested; the label instead requires the full date. 662 made five
unsuccessful executions, repeatedly trying type conversions instead of investigating
missing values, then submitted numbers unsupported by any successful observation.
The current `completed` status records protocol completion, not execution success
or correctness; it is therefore misleading if used as an execution-success rate.

A separate read-only CSV check found one invalid/missing Close/Open pair among
2,176 rows. Omitting it gives sample SD 284.61, matching the label; the computed
float median rounds to 1.30 versus label 1.31, so rounding/data assumptions need
further audit before asserting a fully corrected answer. This diagnostic does not
change the official score or prompts. A3 options should now consider evidence-
grounded completion, error diagnosis/replanning, and explicit constraint checks;
plain task decomposition alone is not established as the remedy.

### A2 verification v1 — implemented

This section supersedes A2's earlier attempt-only completion rule. A2 now uses
`react-verification-v1` in `agents/verification.py`, shared by any future A3.
The Hard10 manifest/report records this version and hashes the verification module.
Preserve earlier A2 results; rerun the full selection into a new directory for
comparisons. Changes to prompts/code already prevent resuming old manifests.

Deterministic final checks require: (1) the latest execution succeeded, (2) its
stdout is not truncated, (3) final contains unique, nonempty answer components
and no other prose, (4) names match the task renderer's Answer format section,
and (5) every value matches a unique component in that execution's stdout.
Required names come from the question, never labels. Unstructured callers without
an Answer format section still get syntax/evidence checks, but not completeness
checks. Final formatting changes must be produced by code and executed again.
Diagnostic outputs remain permitted; a successful diagnostic is insufficient
unless it prints the proposed final components. Failed checks are traced and fed
back within the original budgets. If the last execution failed and execution is
no longer permitted, return execution_error/timeout with no answer, without
spending a model call soliciting an unsupported final. An earlier successful
execution cannot override a later failed revision.

The existing post-execution model call receives a checklist: inspect constraints,
missing/nonfinite inputs, statistical conventions, rounding, required components
and evidence. The model can inspect or revise code within budget; there is no
separate critic call, model, or hidden retry. Missing-value policies are not
hardcoded from question 662 and benchmark labels are never exposed.

Limits: controller checks verify evidence consistency, not the correctness of
printed numbers or analytical logic. Decimal precision described in natural
language is checked by the prompted model, not a generic hardcoded parser. Thus
178 is not guaranteed fixed, and the 572 specification conflict remains. The
trace marks deterministic checks explicitly; it does not claim model checklist
compliance is independently proven. No live results have been collected for v1.

### A3 planner implementation plan — proposed, not implemented

Proposed research question: does explicit decomposition and progress tracking
improve completion over verified ReAct, with the same model, input, history,
tools, verification policy and total call/execution limits? This would replace
A3's original generic-memory treatment; retain that history as an abandoned
proposal if this planner design is adopted. Plan state is task-local memory,
not a separate memory intervention or retrieval system.

1. Add `PlanStep` and `PlanState` contracts in `core/schemas.py`: stable step ID,
   concise task, dependency IDs, pending/done/blocked status, and execution-event
   references. Proposed bounds: at most eight steps and 4,000 serialized characters.
   No answer labels or private chain-of-thought fields.
2. Implement `agents/planner.py` for validation and state updates: unique IDs,
   existing dependency references, no dependency cycles, bounded updates and
   valid execution evidence references. Reject invalid updates and retain prior
   state, with a logged observation. A reference shows provenance, not correctness.
3. Add an optional planner strategy to the existing ReAct controller, leaving A2's
   action parser and prompts unchanged. A3's first model response includes a plan
   and execute action in the same request; no separate mandatory planner call.
4. On later calls, include the latest plan alongside full history. Allow progress
   updates and justified revisions after observations; completed computational
   steps reference successful executions. One execution may complete several
   steps. Verification runs identically in A2 and A3. Do not force one call per step.
5. Gate A3 final on plan coverage plus the shared verification checks. Unfinished
   or blocked required steps produce feedback within budget, otherwise a failure.
   Planner state resets per task. Trace plan creation, changes, evidence references
   and revisions separately from tool results.
6. Test invalid/cyclic plans, failed evidence references, revision after error,
   several steps completed in one execution, final with pending work, budgets and
   task reset. Compare A2/A3 on identical inputs, and verify A2 behavior is unchanged
   when the strategy is disabled.
7. Freeze a small DABstep feasibility selection before scoring, after confirming
   accessible assets and evaluation. Implement its own loader/answer verifier
   rather than forcing DABench @name[value] contracts onto it. Extend sandbox
   approved file types/read-only mounts for required supporting documents. Freeze
   suitable equal A2/A3 budgets before experiments and report this benchmark
   separately from Hard10. Planning and verification tokens count in total usage.

Implementing the planner does not depend on adopting DABstep; however, longer
questions with meaningful dependencies are a better test of its hypothesis.
Proposed ownership: architecture teammate owns planner/controller integration,
infrastructure owner reviews shared schema changes, evaluation owner owns task
selection and benchmark adapters. No extra agents or orchestration framework.

### Verified A2 Hard10 observed result

Run `20261207T032257Z-389c4f9dad7e43c592b774bb2f6ed15c` scored 7/10 under
react-verification-v1, failing 496, 572 and 662. Totals: 23 model calls, 13
executions, 50,034 tokens and 36.68 seconds. Compared with the earlier A2 trial,
178 now follows fixed-decimal formatting and passes. 496 regressed: code used
Year > 2000 (consistent with the question's 'beyond 2000'), missing the explicit
constraint '2000 and beyond' (Year >= 2000). The evidence gate passed because
final matched stdout; it does not verify analytical constraints automatically.

662 failed twice, then dropped missing price changes and successfully computed
median 1.30 and sample SD 284.61. This is actual execution recovery, unlike the
previous unsupported final. Independent standard-library checks of the local CSV
found median 1.300995 (both float and exact Decimal subtraction), rounding to 1.30
under half-up and half-even; the label 1.31 is not explained by those rounding
modes. Treat this as a local data/label discrepancy requiring upstream audit,
not a proven agent arithmetic error. 572 remains the previously documented date
format conflict. Keep official scoring unchanged and report these diagnostics
separately. Single trials plus changed prompts do not establish causal effects.

### DABstep A2 trace audit — existing runs, no prompt changes

Reviewed the complete three-task A2 run at
`result/dabstep/20261207T040005Z-b66c057d` and the saved A1 summary
`reports/dabstep_a1_dev3_20261207.json` (A1 raw traces were not present here).
Separate one-task A2 runs also exist; do not pool them or select best answers as
if they were the same preregistered trial. The complete run scores 0/3, uses 16
model calls, 14 executions, 173,964 tokens and 45.93 seconds, versus the saved
A1 summary's 1/3, 3 calls/executions and 28,731 tokens.

1305: A1's reported answer is correct. A2 spends five executions on lookup and
exploration, including a truncated dump of 46 fee rules and unrelated payment/
merchant/acquirer exploration. None computes the requested average fee. The
final 0.573981 has no numerical execution evidence; the native-answer validator
accepts it. This is inefficient task focus plus unsupported completion, not a
correct result rejected by verification.

1753: A2 returns the same 26 IDs as A1, missing the same eight labeled IDs. Its
code directly compares merchant capture_delay '1' with fee rule strings, rather
than interpreting '<3' as an inequality. The supplied manual documents range
semantics. This is a semantic rule-matching error; more calls alone do not repair
it. The existing A1 summary attributes all eight omissions to this branch.

1871: A2 spends three executions inspecting inputs; its fourth defines a helper
without producing results, and the fifth still has unfinished calculation code
and raises 'No matching fee'. The final execution-error gate prevents an
unsupported final answer. Removing that gate does not repair the missing
calculation. An earlier separate one-task run did emit an unsupported wrong number.

Recommendation: retain gates, complete native evidence validation, and improve
A2's generic execution discipline (use supplied context, perform targeted probes,
interpret documented rules, keep observations concise, produce complete runnable
calculations under fresh-process semantics). Treat these three tasks as development
cases after tuning; use additional preselected tasks for evaluation. A larger
budget is a separate ablation, not a simultaneous change. Avoid implementing
explicit plan state in A2 if the intended A3 intervention is a planner.

### DABstep A2 prompt revision — dabstep-react-v2

Revised only A2's benchmark-specific instructions in agents/dabstep_prompts.py.
The common input/A1 prompt, model settings, tools, call budgets and native final
validator are unchanged. Instructions now favor complete calculations when the
supplied context suffices, targeted diagnostics, concise output, explicit manual
semantics, self-contained scripts, diagnosis before repeated fixes, and copying
an executed final answer. No task IDs, reference values, case-specific solutions,
planner state or extra model calls were added. REACT_PROMPT_VERSION identifies
this proposal as dabstep-react-v2; existing run manifests capture the exact prompt
and file hash. The native validator remains a no-op: evidence discipline here
is prompted, not controller-enforced. Do not claim this revision closes that gap.

Run a fresh DABstep A2 directory to evaluate the revision; preserve earlier runs.
These three inspected tasks are development cases after tuning. Test generalization
on additional preselected tasks, and test larger budgets separately. Existing
DABstep/ReAct tests: 24 passed, one opt-in integration test skipped. No paid model
run was launched by this change.

### A3 planner-v1 implemented

The user requested implementing planning; this adopts the plan-guided A3 option
and supersedes the original generic-memory A3 proposal. `agents/planner.py`
validates PlanState/PlanStep contracts. `ReactAgent(planning_enabled=True)` adds
plan instructions and schema fields to the existing A2 controller without changing
A2 when disabled. A3 runs via --architecture A3 in both benchmark runners; DABstep
also accepts --architecture all for A1/A2/A3 (`both` retains its A1/A2 meaning).

Each action includes a full `plan` snapshot with steps and revision_reason.
Initial steps must be pending; each has a stable ID, task, dependencies, status
and execution evidence IDs. All steps remain in later snapshots; revised tasks
must reopen, and structural revisions need a reason. Done steps cite preceding
successful execution IDs (the model-call number shown in observation_id), with
all dependencies done. Multiple steps may share one execution. Invalid snapshots
are rejected transactionally, preserve prior state and consume a model call.
Final requires all steps done before the existing answer validator is applied.

Plan snapshots and revisions are traced as plan events. Each run has fresh plan
state; full ordinary history remains. Limits are eight steps and 4,000 serialized
characters. Budgets are still config.react's six model calls/five executions;
plan generation/updates are part of those calls and all tokens are accounted.
Manifests record planner-v1, combined prompts and relevant code hashes. Native
DABstep final evidence matching remains the same limitation as A2; the plan gate
validates provenance existence, not what code actually established, nor whether
the model omitted a requirement. No claims of verified analytical correctness.

Tests cover cycles, unknown/duplicate dependencies, bounds, missing/failed/future
evidence, transactional validation, revisions, incomplete finals, shared evidence,
recovery, native output and task resets. DABstep A3 prepare-only passed for all
three local dev IDs without model or Docker calls. No paid A3 run was launched.

### A3 DABstep trace audit — run 20261207T042006Z-07c7547e

Observed 1/3 official accuracy, 2/3 protocol completion, 12 model calls, 9
executions, 146,880 tokens, and 42.35 seconds. Task 1305 passes with two executions
and three calls: MCC lookup followed by a complete fee-rule average. Compared
with the older A2 exploration trace, this is focused progress, but NOT an isolated
planning effect: manifest comparison confirms identical config/task packets but
different base A2 system prompts (A3 inherits dabstep-react-v2; the saved A2 batch
used the earlier prompt). Rerun revised A2 before making planner-effect claims.

1753: three successful executions yield an empty answer, which the task permits
syntactically but is wrong here. Code rejects empty merchant_category_code lists
via `is not None` plus `not in []`; all 34 reference rules have empty MCC lists,
so every reference rule is rejected. Code also compares capture-delay '1' to
'<3' as strings, and mishandles empty ACI lists. These are semantic bugs, not
execution failures. At model turn 2, the plan marks rule evaluation done citing
observation 1, which only printed monthly statistics/range categories and never
ran rule matching. The validator only checks that observation 1 succeeded; it
cannot establish that the observation proves that particular step. The later
repeat produces the same empty answer without investigating exclusion counts.

1871: initial plan has only 'Load datasets and inspect structure'; additional
steps are appended as work proceeds, so the plan behaves as a retrospective log,
not an initial end-to-end decomposition. The first three calls gather inputs.
Execution 4 assumes a matched fee exists and indexes [0], raising IndexError after
reporting zero matches. It also retains the wrong string-based capture-delay
comparison. Call 5 proposes another script with the same matching/indexing issue,
but marks simulation done citing failed observation 4. The controller rejects
that snapshot and does not execute the proposed script. Five model calls have
then been used; the sixth is final-only, with failed latest execution, so the
controller terminates execution_error. Only four executions occurred. Relaxing
failed-evidence checks would be inappropriate; the proposed repair also retains
the causal code defect.

Next improvements to consider, not implemented during this audit: require an
initial plan covering the requested final deliverable; keep failed steps pending
or blocked during repair; give explicit step-completion criteria and inspect
observations before accepting a done claim; use general rule-predicate diagnostics
and sanity checks for unexpected empty results. Machine-verifiable evidence
relevance would require a stronger artifact/assertion contract, not just execution
IDs. Keep the controller's no-failed-evidence safeguard. If increasing the repair
budget, do it as a separate version shared by A2/A3. No code/prompt changes or
paid evaluations were made for this analysis.

### Shared persistent memory design — December 6, 2026

**Status: architecture target; the initial memory-v1 implementation is documented
below.** Add a small, versioned knowledge store
that both ReAct and plan-guided ReAct can read. Planning remains independently
switchable. This extends the implemented planner rather than replacing it, and
provides the shared-memory foundation for future separate Planner/Coder/Verifier
roles. Inline `PlanState` is task-local working state; it is neither persistent
memory nor a separate multi-agent architecture.

The research question is whether reusable knowledge improves accuracy and cost,
and whether its benefit depends on planning. Current DABstep inputs already
include the manual and schema samples. Memory therefore adds validated
interpretations, join/grain knowledge, reusable computations, and experience;
it does not introduce first access to those source facts. The audited semantic
rule-matching failures motivate this design but do not establish its effectiveness.

#### Storage boundaries and contents

Keep three distinct boundaries:

1. **Task state:** current plan, observations, retrieved record IDs, generated
   code, and answer. Reset per question; retain the same history policy across
   comparison conditions.
2. **Published memory:** one immutable snapshot, shared by every role and fixed
   for a scored evaluation. No evaluated task can modify retrievable memory.
3. **Development archive:** raw traces and candidate records for offline
   extraction and consolidation. Evaluation traces are saved separately for
   analysis and cannot enter this builder until that evaluation is concluded
   and those questions are explicitly retired from held-out use.

| Record type | Contents | Validation and provenance |
| --- | --- | --- |
| Data card | Table grain, units, join relationships/cardinalities, observed uniqueness, missingness caveats | Reproducible profiling and source hashes; observed uniqueness is not a guaranteed business key |
| Domain rule | Atomic rule, applicability, exceptions, examples | Manual section references and source-supported semantics |
| Helper | Parameterized Python computation, signature, preconditions, limitations, usage example | Sandbox tests, dependency versions, and permitted development evidence |
| Lesson | Failure symptom, diagnosed cause, conditional repair, counterexample | Execution/source references; distinguish an observed failure from a speculative diagnosis |
| Episode | Short task/attempt summary and outcome, linked to the full trace | Explicit evidence status, including failed attempts and unresolved results |

Source-derived cards are a versioned cache; learned lessons and procedures are
durable experience. Do not store question-ID-to-answer mappings or treat cached
aggregate answers as reusable procedures. Retain raw traces as provenance, but
retrieve bounded episode summaries by default.

Proposed filesystem layout:

```text
memory/
  snapshots/<snapshot_id>/
    manifest.json
    index.jsonl
    cards/
    rules/
    helpers/
    lessons/
    episodes/
  candidates/
```

Each record has `id`, `kind`, a short retrieval description, tags, applicability,
body path, source citations/hashes, development execution references, validation
checks, dependency IDs, and supersession status. Use explicit states such as
`candidate`, `verified`, `conflicted`, and `deprecated`; only approved records
are published. “Verified” identifies the checks actually passed: execution
success, a unit test, source support, and agreement with a development label
are different evidence, not interchangeable guarantees of correctness.

The snapshot manifest pins approved development IDs, data/manual hashes, builder
and model versions, dependency versions, record hashes, and validation results.
Dependency links allow changed source rules to invalidate affected helpers and
lessons. Quarantine conflicting claims until resolved against source evidence.

#### Runtime retrieval and shared access

Implement the store behind `agents/memory.py`, with a small interface:

```python
index(allowed_kinds, max_tokens)
search(query, allowed_kinds, dataset_version, limit)
fetch(ids, allowed_kinds, max_tokens)
```

Inject a compact index at task start. Search returns record IDs, short
descriptions, applicability, and evidence metadata; fetch returns bounded record
contents. Start with file/column/tag matching and lexical ranking with stable
tie-breaking. A vector database, embeddings, and LLM query rewriting are not
required for the initial implementation. Freeze index, result, and fetch bounds
after development testing; do not silently truncate provenance or preconditions.

All roles use the same snapshot and access controls. A future Planner can fetch
rules and procedure summaries, a Coder helper contracts and source, and a
Verifier assumptions, source evidence, and validation results. Different
retrieval selections do not imply different stores. The Router relies on current
task status. During evaluation, none of these roles can publish memory updates.

Add memory tools as optional controller actions without changing behavior when
memory is disabled. Log queries, returned/fetched IDs, snapshot identity, and
context size. An LLM request choosing a retrieval action consumes the shared
model-call budget; retrieval output contributes to subsequent input tokens.
Retrieval is not a free extra reasoning loop. Keep the allowed memory tools and
retrieval limits identical in memory-enabled controller comparisons.

For initial helper execution, fetch approved helper source and include it in the
self-contained sandbox script. The current sandbox starts fresh per execution
and does not permit arbitrary Python module mounts. A later optimization may
mount only the approved helper directory read-only at a fixed import path;
record its snapshot hash and remove that access in helper-disabled conditions.
Do not import generated helpers into the host process or broadly relax input
allowlists. Log source retrieval; explicit helper-use instrumentation is needed
before claiming actual helper invocation counts.

Keep deterministic answer-evidence guards common across conditions, distinct
from the additional LLM Verifier promised in the proposal. Complete the native
DABstep evidence-validation gap before claiming equivalent guarantees to
DABench. Agreement with memory is not independent verification: every role can
reuse the same incorrect helper or rule.

#### Offline construction, validation, and consolidation

Use a batch workflow: **extract → validate → consolidate → publish**.

1. Profile approved source files and extract manual-backed atomic rules.
2. Run development tasks and archive code, observations, outcomes, and costs.
3. Propose reusable helpers and conditional lessons from those records.
4. Validate candidates against source semantics and sandbox tests. Helper tests
   should cover documented boundaries, missing/empty values, unsupported cases,
   unmatched or overlapping rules, units, and aggregation denominators as
   applicable. Never silently choose the first matching rule without source
   justification.
5. Deduplicate, reconcile conflicts, and retain links to supporting traces.
6. Publish an immutable snapshot and freeze it before evaluation.

This batch script is the proposed “dreaming” step; it needs no continuously
running agent. Initial priorities are source-backed rules and a few tested
helpers, followed by lessons and selected episode summaries. Data cards should
add grain/join semantics rather than merely duplicate existing schema prompts.
Memory construction should use the same model if results are described as a
same-model architecture comparison. A stronger teacher is a separately disclosed
intervention. Record failed construction attempts as well as accepted outputs.

Only approved development questions/traces may guide consolidation. Shared
benchmark data and manuals remain valid source inputs; held-out questions,
answers, and execution traces cannot guide tuning or snapshot updates. The
currently public DABstep configuration has 450 default and 10 development
questions, so explicitly establish the scoring/submission route and reserve
evaluation questions before making performance claims. Questions already used
to diagnose or tune the agent are development cases. A holdout from the public
dev split must be reported as such, not as official test performance.

#### Evaluation and required ablations

Use explicit condition names rather than overloading the existing A1/A2/A3
runner labels. Preserve one-shot as an additional baseline if useful.

| Controller | Memory disabled | Same frozen snapshot enabled |
| --- | --- | --- |
| ReAct | ReAct | ReAct + memory |
| Plan-guided ReAct | Planning | Planning + memory |

This four-condition comparison tests memory alone, planning alone, and their
interaction. Estimate the interaction as
`(planning+memory − planning) − (ReAct+memory − ReAct)` on paired accuracy
outcomes; a positive point estimate alone does not establish synergy. Later
separate Planner/Coder roles constitute an explicitly named additional condition,
not a relabeling of inline planning. The submitted proposal's full multi-agent
system still requires those roles, routing, an LLM Verifier, and parallel
trajectories; this memory design supplies their common store.

Remove each memory category one at a time from a preselected full-memory
condition. Separately ablate the LLM Verifier and three-versus-one trajectories
once implemented. Enforce category filtering in the initial index, search,
fetch, automatic injection, and helper mounts. Keep original data/manual access
and common deterministic guards available. Removing richer data cards must not
also disable source-schema verification. Define the no-LLM-Verifier routing and
candidate-selection behavior before evaluating that ablation.

These category removals measure **runtime access to representations**. Removing
rule prose does not remove rules encoded in retained helpers; removing episode
retrieval does not erase lessons distilled from those episodes. To measure a
construction source instead, rebuild the snapshot without that source and its
derived descendants. Report which question each ablation answers and preserve
provenance to make this distinction auditable.

Hold model/settings, source context, sandbox semantics, common guards, questions,
and total per-question inference budgets fixed. All roles, retrieval decisions,
verification, retries, and candidate trajectories share that budget. Freeze any
necessary budget revision for every compared condition before scored runs.
Report offline construction/consolidation cost separately, plus amortized total
cost for a stated number of questions. Include failed runs in resource metrics.

Report Easy/Hard accuracy, paired differences and uncertainty, structural versus
silent errors, execution recovery, latency, tokens, cost per correct answer, and
memory-helped/memory-harmed cases. Retrieval coverage and helper use are
diagnostics, not proof of causality. DABstep Hard questions include related
parameterizations; use family-aware uncertainty where a reliable mapping exists,
otherwise disclose dependence. If ablations use a smaller preselected stratified
subset, run their full-system control on that same subset and state the resulting
limits on precision. No cherry-picking tasks after inspecting outcomes.

#### Implementation sequence and research basis

1. Validate the implemented planner and common native-answer evidence checks.
2. Implement the versioned store, optional retrieval actions, category filtering,
   and trace/manifest integration.
3. Populate source-backed rules, useful cards, and a small tested helper library.
4. Add selected episodic summaries, conditional lessons, and batch consolidation.
5. Freeze a snapshot and manifests; run the planning × memory comparison and
   required category ablations before expanding orchestration.

Focused checks should cover disabled-mode behavior, snapshot isolation and
version mismatch, retrieval bounds, category access through every path, helper
behavior at semantic boundaries, candidate rejection, and separation of
development inputs from evaluation logs. This section adds no implementation or
claim of a new scored result.

Research rationale and qualifications:

- [MemCurrent](https://www.databricks.com/blog/memcurrent-designing-persistent-memory-production-agents)
  supports traces plus derived knowledge, index/search/fetch, and offline
  consolidation. Reported pass rates are 35.8% episodic-only, 66.1% derived-only,
  and 68.4% combined on its internal benchmark. These motivate prioritizing
  derived knowledge, not a prediction of DABstep gains.
- [NVIDIA's DABstep system](https://huggingface.co/blog/nvidia/nemo-agent-toolkit-data-explorer-dabstep-1st-place)
  supports reusable helpers, but its result combines stronger-model preparation
  and test-question-conditioned reflection. Do not describe it as a controlled
  same-model, frozen-dev-only memory result or copy that adaptation into ours.
- [Snowflake verified queries](https://docs.snowflake.com/en/user-guide/views-semantic/verified-query-repository)
  motivate trusted computation examples and verification metadata;
  [LangMem](https://langchain-ai.github.io/langmem/concepts/conceptual_guide/)
  motivates explicit extraction and consolidation.
- [DS-STAR](https://arxiv.org/html/2509.21825v4) supports planning and grounded
  verification, not an isolated cross-task-memory effect.
- The [Spark 34× comparison](https://www.databricks.com/blog/built-agents-case-spark-declarative-pipelines)
  concerns engine-level declarative validation versus procedural pipelines. It
  does not establish that an LLM Python schema checker yields that saving.
- [DABstep](https://arxiv.org/html/2506.23719v1) uses quasi-exact scoring with
  type-specific normalization/tolerance; do not describe all answers as literal
  string equality or reuse the DABench answer contract.

Full research and source qualifications are in
[Data analysis agent memory architecture](reports/Data%20analysis%20agent%20memory%20architecture.md).

### Persistent memory v1 implemented — December 7, 2026

Implemented the runtime foundation in `agents/memory.py`, composed with both
ReAct and planner-v2. A validated snapshot is explicitly supplied when memory is
enabled; disabled mode retains its prior action schema and prompt. The store
loads an isolated copy, verifies source/record/manifest hashes, and filters
categories in the index, lexical search, direct fetch, and exposed dependency
metadata. Records require provenance, applicability, declared checks, approved
development IDs, and an acyclic dependency graph. Publication rejects candidates
and unknown dependencies but does not independently prove semantic correctness.

An initial index is injected once per task. Search/fetch actions consume ordinary
model calls without executions or plan updates; they cannot serve as successful
execution observations and are prohibited on the final-only turn. Traces record
snapshot settings, retrieval requests and complete bounded responses. All task
history resets between questions; no runtime write or consolidation action exists.

Implementation choices relative to the proposal: records are stored together in
`records.json` beside a content-addressed `manifest.json`, rather than one body
file per category. Retrieval bounds are compact serialized UTF-8 bytes, not
estimated tokens: 6,000 for the index and 16,000 per search/fetch response, with
five search results and three fetched IDs. Whole records are omitted with a
count if they do not fit; provenance and applicability are never cut off.
These are initial defaults, not experimentally optimized or frozen study settings.

`python -m scripts.build_dabstep_memory` publishes six source-only rule records
using pinned context hashes and exact manual statements. Hand-authored
interpretations retain uncertainty around empty lists, interval endpoints, and
the manual's inconsistent fraud-ratio wording. The builder reads no task labels
or traces and uses no LLM. This is curated source memory, not demonstrated
cross-task learning. Helpers, cards, lessons and episodes are supported record
types but are not populated by this seed; automatic extraction/consolidation and
helper validation remain subsequent work.

The DABstep runner accepts `--memory-snapshot` and `--memory-kinds` for A2/A3,
records explicit condition names and snapshot/category/bound settings, verifies
current source hashes, and refuses resume when the condition changes. A1 remains
unchanged. `--prepare-only` validates this configuration without paid inference.
The generic controller accepts memory for either benchmark, but Hard10's CLI
does not yet expose it. Native DABstep answer-evidence limitations are unchanged.

Tests cover integrity/tampering, dataset mismatch, direct-fetch category bypass,
whole-record bounds, candidate/dependency rejection, call accounting, planner
composition, retrieval-versus-execution evidence, final-only restrictions, and
task reset. No paid model run or claim of improved benchmark accuracy accompanies
this implementation.

### Planner-v2: initial coverage and completion evidence

After the user reported revised A2 still scored zero, proceeded with the A3 audit
recommendations. No model, tool, call-budget, A2 prompt or benchmark scoring changes.
A3 now requires exactly one `kind=deliverable` step in its initial plan, every step
has an observable `acceptance` condition, and every done step has a short exact
`evidence_quote` found in stdout/stderr of a cited successful observation. Pending
or blocked steps cannot claim a completion quote. Acceptance/kind changes count as
structural revisions and require reopening before completion. Invalid snapshots
still preserve prior state and consume a call; feedback explicitly instructs the
model to keep failed steps pending/blocked while proposing repairs.

Planner instructions require a full task decomposition through the actual requested
answer up front, instead of an inspection-only log. They add generic diagnostic
advice for unexpected empty matches: predicate-level counts, representative rejected
rows and manual-defined range/null/empty-list semantics. No case IDs, labels or
benchmark-specific answers are added. One execution may still satisfy several
steps. The eight-step/4,000-character plan limits and 500-character quote bound
keep the contract compact; all planning tokens count toward normal model usage.

The controller verifies the existence of a deliverable step and the literal source
of quotes; it cannot certify that the deliverable fully covers the question or that
a quoted observation semantically proves its acceptance criterion. A model may
still misinterpret rules or cite irrelevant but real output. This limitation is
explicit rather than claiming semantic verification. Native DABstep validation
remains unchanged. New run manifests identify planner-v2 and code/prompt hashes;
old runs must remain separate. Tests: 80 passed, eight opt-in checks skipped.
No paid evaluations or image rebuilds were performed for this revision.

### Planner-v2 pilot trace review

Run `result/dabstep/20261207T043845Z-e483572b` scored 2/3 (1305 and 1753),
versus planner-v1's 1/3. It used 14 model calls, 11 executions, 194,810 tokens
and 53.03 seconds of summed agent latency. This is a three-case development
result after inspecting these cases, not a held-out estimate or an isolated
measurement of the planner's causal contribution.

- 1305 computed 0.123217 from 46 matched rules in two executions. Its first
  output was still truncated from printing rule records, but the second
  execution computed the answer from the files directly.
- 1753 produced all 34 expected fee IDs. Its final script interprets capture
  delay `1` as satisfying `<3`, treats empty account/MCC/ACI lists as unrestricted,
  and uses fraudulent transaction value divided by total transaction value.
  One model call was rejected for a quote containing a literal escaped newline;
  it repaired the quote and finished with six model calls/four executions.
- 1871 exhausted five executions, then terminated with `execution_error`:
  `No matching fee for payment 16900553593`. Its final script still compares
  capture-delay strings literally, computes fraud by transaction count rather
  than value, and arbitrarily selects the first rule when several match. The
  fourth execution already reported zero to four matches per transaction;
  the fifth did not resolve the matching semantics before attempting totals.
  The first three executions were preparatory; no repair execution remained.
- Completion evidence is still only syntactically grounded: both 1753 and
  1871 marked the deliverable done using intermediate statistics. In 1871,
  `Jan payments count: 1201` was accepted as evidence for a completed fee delta.
  The failure gate prevented an unsupported final answer, but the plan itself
  did not establish semantic completion.

Next experimental priorities: require an early end-to-end candidate calculation
and reserve repair capacity; bind deliverable evidence to a distinct printed
answer artifact; evaluate frozen revisions on additional unseen tasks. Literal
answer linkage would strengthen provenance, not prove numerical correctness.
No agent behavior or budgets changed during this trace review.

### Executed answers, automatic retrieval, and helper memory — December 7, 2026

Implemented three changes following the A3+memory run
`20261207T062441Z-c50c83fe`. That run loaded all six memory index entries but made
no search/fetch calls. Task 1753 exhausted execution capacity on a percentage
parser error; 1871 submitted an answer without executing a fee-difference
calculation. These are development diagnostics, not held-out effectiveness claims.

**Executed final-result contract (`dabstep-evidence-v1`).** DABstep A2/A3 now
require the latest successful, nontruncated execution stdout to contain exactly
one `DABSTEP_RESULT: {"answer": "..."}` line. The result has exactly one string
field; duplicate JSON fields, extra lines/fields, missing envelopes and final
answer mismatches are rejected. An explicitly marked empty string remains valid.
The submitted benchmark answer is the inner native string, never the envelope;
scoring is unchanged. Failures produce feedback within the original budgets.
A1 retains its one-shot native stdout contract. Planner-v2 quote checks remain,
but cannot bypass this final gate. This enforces provenance, not whether code
actually implements the correct analysis or avoids printing a guessed literal.
The controller accepts an explicit evidence validator; the DABstep runner binds
it for both A2 and A3. `dabstep-react-v3` documents the new output protocol.

**Automatic retrieval (`lexical-prefetch-v2`).** Before the first model call,
rank records by deterministic lexical overlap of the question/guidelines with
record tags/descriptions. Exclude the shared source-context section from the
query. Inject up to three complete records within 16,000 compact UTF-8 JSON
bytes, in addition to the index. Keep optional search/fetch, with their existing
call costs. Prefetch consumes no model call but its contents count as input
context on subsequent calls. Trace the query, selected records and omission
count; apply category filters before ranking/loading and preserve per-task reset.
`--no-memory-prefetch` disables this new channel for a controlled comparison.
Manifests include retrieval policy, enabled state and bounds, preventing resume
across changed conditions. Record storage remains memory-v1 compatible.

**Tested procedural memory (`dabstep-procedural-seed-v2`).** The source-only
builder now adds `helper.range-predicates` to the six manual-backed rules. The
reviewed source in `memory_assets/range_predicates.py` handles numeric comparison,
percent bounds on both sides of intervals, k/m scales, capture-delay categories,
and null rule wildcards. Actual fraud inputs are fractional ratios. Hyphen
intervals require explicit endpoint-inclusivity arguments; literal immediate/manual
categories are not converted to invented numeric days. Invalid syntax, empty-list
rules and nonfinite actual numeric values fail explicitly. The helper does not
choose complete matching/aggregation semantics or settle ambiguous business rules.

Before publication, append `memory_assets/range_checks.py` to the helper source
and execute 41 boundary, scale, literal-category and invalid-input checks in the
existing isolated Docker sandbox, with no task data mounts. A failed check blocks
publication. Record source/check hashes and the resolved image ID in the snapshot.
`--rules-only` preserves a no-Docker rule-only build; `--sandbox-image` permits an
explicit image override recorded by resolved ID. Runtime helpers are still copied
into self-contained scripts; no host execution or automatic module mount is added.
The builder reads no question labels or evaluation traces and makes no LLM calls.

Keep these interventions distinct in experiments: use the new common evidence
contract for every A2/A3 control, switch prefetch independently, and ablate helper
access on the same frozen snapshot. Previously scored runs must remain separate.
No paid benchmark evaluation was launched as part of this implementation.

## Demo experiment of December 7

A1 runs one Python program. A2 uses ReAct. A4 adds one dedicated planning call. A5 extends A4 with an independent semantic verifier. The same frozen snapshot can supply reference records to the planner, coder and verifier. Prefetch, search and fetch expose text, including helper source. The sandbox does not import the helpers automatically.

```mermaid
flowchart LR
    Q[Question and documentation] --> P[Planner]
    P --> C[Coder]
    C --> S[Python sandbox]
    S --> C
    C --> E[Evidence validation]
    E --> V[Independent verifier]
    V --> R{Accept or revise}
    R -->|Accept| F[Native answer]
    R -->|Revise once| C
    M[Frozen memory] --> P
    M --> C
    M --> V
```

The verifier reviews the first supported candidate and names a concrete check when requesting revision. The router only accepts a repair backed by a new execution. A repaired answer receives the deterministic evidence check, without another semantic review. All roles share six model calls and five executions. Exhausting the repair budget leaves the task unresolved. Compare A5 + memory with A4 + memory to measure the effect of adding review under that same cap.

The five primary conditions are A1, A2, A2 + memory, A4 and A4 + memory. The public development set supplies immediate scores. The frozen 30-task pilot measures operations and cost. A full submission combines those 30 IDs with the complementary 420. Report official scores only after the hosted evaluator returns them.

## A6 with optional domain tools

A6 uses a structured domain brief, a planner, a coder and a blind verifier. The verifier sees the original task, files, profile, memory and tools. It cannot see the domain brief, plan, candidate or coder feedback. Each branch executes a separate Python program. The router accepts identical executed answers, retries failed scripts and asks an adjudicator to resolve disagreements when budget remains. A successful adjudication can select either executed candidate or compute a replacement. The six-call limit covers all roles. With no budget left the router prefers a supported coder answer, then a supported verifier answer.

Use `--architecture A6 --domain-tools` for the experimental tool library. Omit `--domain-tools` for the original predicate interface. The tool flag is independent of memory. It loads local reviewed code even when a snapshot is absent. Disabling the memory helper category alone does not disable this tool library. The run manifest hashes both the library and numeric predicates. Snapshot text and question files cannot add executable tools.

The controller ranks tool descriptions by keyword overlap with the question alone and shares matching signatures with the agents. The sandbox exposes all four functions and `search_tools(query)`, which returns a dictionary of matching descriptions. Python programs can compose calls in one execution. There is no separate Vertex function-calling turn. The trace records retrieval under `memory.tool_search` and tool names under `execution.tools_used`. Tool names come from stderr diagnostics, so they are useful for debugging but cannot prove correctness.

| Function | Scope and result |
|---|---|
| `filter_fee_rules(**attributes)` | Matches only the supplied dimensions of a hypothetical quote. Returns fee dictionaries. |
| `average_fee(rules, transaction_value)` | Computes the unweighted mean fee in EUR for a nonempty set of rules. |
| `monthly_features(merchant, year, month)` | Counts payments and computes calendar-month volume, disputed volume, and their ratio in fractional units. |
| `match_transaction_fees(merchant, year, month, rates=None, fraud_aci=None)` | Returns every payment with fee IDs, amounts by ID, and an optional mean. Rate overrides map integer rule IDs to basis points. ACI overrides apply only to disputed transactions. |

For a daily question, compute matches for the full month first, then filter by day. A missing match yields an empty mapping and a null mean. Report coverage before interpreting a scenario total. The manual specifies null wildcards. We assume empty lists also match all values and both ends of hyphenated ranges are inclusive. This can overlap at shared boundaries. Do not infer a fine or penalty threshold from a pricing tier. The agent still chooses which metric and aggregation the question warrants.
