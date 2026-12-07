# Design Doc: Data Analysis Agent Architecture Comparison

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
