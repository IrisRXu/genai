# Spec: Data Analysis Agent Architecture Comparison

> Historical proposal and chronological implementation notes. Unchecked boxes
> below are the original acceptance checklist, not a current test report.
> See [rubric coverage](docs/rubric.md) for the December 13, 2026 review and
> [reproduction guide](docs/reproduction.md) for current setup and limitations.

Team: three teammates; individual assignments to be confirmed.

## Overview

Build and evaluate three data analysis agent architectures: **A1**, single-shot Python code generation and execution; **A2**, iterative ReAct with execution feedback; and **A3**, the same ReAct loop with explicit planning and progress tracking. Use the same Gemini model, Python sandbox, initial dataset information, and benchmark questions across architectures.

The research goal is to understand when iteration and explicit task state improve analytical accuracy and whether those improvements justify additional tokens, latency, execution calls, and cost. InfiAgent-DABench supplies the questions, CSV datasets, labels, and scoring logic. We build a small independent agent harness rather than adopt its full framework.

The immediate milestone is an MVP with preliminary results for the December 7, 2026 presentation. Target 15 questions and 45 runs, with a predefined 12-question core completed first. Report pilot findings rather than statistically conclusive claims.

## Functional requirements

- **FR1:** Use Vertex AI through `google-genai`, Application Default Credentials (ADC), project `genai-516923`, location `global`, and model `gemini-3.5-flash-lite` confirmed by the user on December 6, 2026 (verify shared generation settings in the smoke test). The user has successfully tested ADC and inference. All architectures use identical model and generation settings.
- **FR2:** Provide a shared `run(question: str, files: list[str]) -> AgentResult` interface. Include benchmark constraints and answer-format instructions in the task input. Give every architecture the same initial CSV metadata and sample.
- **FR3:** A1 makes exactly one model call and at most one Python execution. Its generated code prints the final benchmark-formatted answer. It receives no execution feedback and performs no model-based repair or answer reformatting.
- **FR4:** A2 uses a bounded ReAct loop with structured execution/final-answer actions and raw interaction history. It can inspect data, observe stdout/stderr and errors, and revise code. Record malformed actions, exhausted budgets, API failures, and execution failures distinctly.
- **FR5:** A3 uses the same loop, full history, tools, verification and budgets as A2, adding a bounded plan with dependencies, progress and successful execution references. Create/update it within ordinary action calls, require completed steps before final, and reset it between tasks. This replaces the original generic working-memory proposal.
- **FR6:** Execute generated Python in a common Docker sandbox with read-only task datasets, network disabled, execution timeouts, resource limits, and isolation between tasks. Capture stdout, stderr, exit status, and timeout status. Do not mount credentials or benchmark labels into the sandbox.
- **FR7:** Load pinned InfiAgent-DABench questions, labels, and CSV files. Preselect 10–15 in-scope questions, targeting five per upstream difficulty level. Exclude predictive modeling tasks and record selection/exclusion reasons before inspecting agent performance.
- **FR8:** Reuse the upstream answer parser and comparison rules through a small adapter. Require `@answer_name[value]` output directly. Count all selected questions in the denominator, including missing answers and failed runs; do not inherit upstream's omission of empty/missing responses.
- **FR9:** Record per-task answer, completion status, correctness, input/output/thinking/total tokens, model calls, execution calls, elapsed time, estimated model cost, and execution traces. Distinguish task completion and execution success from answer correctness.
- **FR10:** Preserve DABench question fields and label IDs at the dataset boundary. Export compatible `id`/`response` JSONL separately for each architecture/trial, with richer metrics and traces in linked run artifacts. Require benchmark answer formatting directly; do not use the upstream model-based reformatter in scored runs.
- **FR11:** Run the same fixed questions under all three architectures. Export per-run JSONL, summary CSV, comparison charts, and at least one side-by-side qualitative trace. Support resuming interrupted experiments without overwriting prior attempts or choosing the best answer.

## Non-functional requirements

- Pin dependencies, sandbox image, benchmark/evaluator revision, question IDs, prompts, and generation settings. Record these in each experiment manifest.
- Keep model, input context, available libraries, answer extraction, and scoring matched across conditions. A2 and A3 have identical call budgets; A1 intentionally has a smaller budget.
- Keep full history in both A2 and A3 so the first experiment isolates added structured memory rather than also testing context compression.
- Keep credentials outside the repository and generated-code environment. Labels remain exclusive to evaluation code.
- Preserve upstream attribution and license notices: the repository identifies Apache-2.0 for code and CC BY-NC 4.0 for data.
- Set a run/spending cap before experiments. Estimate cost from dated pricing for the exact model and preserve raw usage metadata; unavailable usage is unknown, not zero.
- Keep the implementation small enough for three teammates to develop independently against shared interfaces. Use mocks for parallel development and avoid orchestration frameworks, databases, and a UI in the MVP.

## Acceptance criteria

- [ ] All three architectures run through the common interface with the same configured Gemini model and settings.
- [ ] A1 uses one model call and no more than one execution, including on failure.
- [ ] A2 can observe an execution error and attempt a correction within its budget.
- [ ] A3 maintains structured memory, supplies it to subsequent calls, and resets it between tasks.
- [ ] Sandbox checks demonstrate read-only data, disabled network, timeout enforcement, and isolation between tasks.
- [ ] Evaluator checks cover correct/incorrect values, missing answer components, formatting failures, and empty/missing responses without dropping questions.
- [ ] At least 10 identical benchmark questions are attempted by every architecture; the planned core is 12 and the target is 15.
- [ ] Every attempt records its status, answer, trace, usage availability, latency, and execution count.
- [ ] Results report accuracy with counts/denominators, completion, tokens, latency, estimated cost, and execution calls; failures remain in summaries.
- [ ] Recovery is reported separately from correctness and as not applicable when no execution errors occur.
- [ ] One representative question has a comparison of all three traces, including the first identifiable failure or recovery point.
- [ ] An end-to-end demo and saved backup trace are available for the presentation.

## Out of scope

Predictive modeling and model training, open-ended insight discovery, modification of source datasets, external web search by agents, long-term or cross-session memory, vector databases, multi-agent orchestration, complex visualization generation by agents, production deployment, and broad benchmark superiority claims. In-memory transformations required by benchmark questions are allowed. DABstep, larger benchmark coverage, repeated trials, and fixed-cost comparisons are later extensions.


## Handoff decisions and readiness

See [design.md](design.md#decision-log-and-pre-split-handoff--december-6-2026) for the dated decision log, proposed protocol, field-level contract, owners and open choices. The repository currently has documentation only; no experiments have been run in this review.

Before A1 and A2 development split, agree on the shared task renderer (question, constraints, format, paths and identical metadata), model/action/result fixtures, fresh-process execution semantics, answer-source rules, and call/error budgets. Keep the existing minimal `core/`, `agents/`, and `evaluation/` file structure. Assign one owner to shared contracts and let other teammates develop against fixtures.

Before integration, freeze supported generation settings and retry semantics and verify Docker readiness. Before scored runs, pin benchmark IDs/revision and prices, set spending/task-time limits, and name the run operator and presentation cutoff. Proposed defaults in the design log remain proposals until adopted; record the adopted values in the experiment manifest.

The A1/A2 comparison includes the effect of additional inference and execution budget. It cannot by itself establish that execution feedback alone caused a gain under equal compute. A2/A3 retains identical raw history and call limits; added memory still changes token usage.

## Starter implementation status — December 6, 2026

Shared dataclass schemas, action parsing, task rendering, package skeletons and
contract checks now exist. Token fields are nested in `AgentResult.usage`; call
counts are `llm_calls` and `execution_calls`. Client/sandbox protocols and agent
stubs support parallel development. No live model inference, Docker execution,
benchmark scoring, or pilot results are implemented by this scaffold; MVP
acceptance criteria remain open. See README for the standard-library test command.

## A2 implementation update — December 6, 2026

FR4 now has a controller implementation and deterministic tests in
`tests/test_react.py`. It uses the shared model/sandbox, tracks cumulative usage
and traces, enforces configured budgets, supports execution-feedback recovery,
and validates final-answer syntax without consulting labels. A2 has not yet been
validated on a live Gemini/DABench run. A3, evaluator integration, cost estimation
and the scored pilot remain outstanding; this does not complete MVP acceptance.

## User-reported Hard10 result clarification

For `experiments/hard10.json`, the reported A1 baseline is 7/10 (70%), with failed
IDs 178, 572 and 662; the earlier conversational 9/10 estimate is superseded for
this batch. Per-run evidence is needed to classify failures. Question 572's
requested date format conflicts with its local label; retain official scoring
and disclose this ambiguity separately. A3 planning versus memory remains an
open architectural discussion, not an implemented scope change.

## Verified A2 update

A2 completion now requires final answer components supported by the latest
successful, untruncated execution stdout, with unique/nonempty components and
names matching the task's answer-format section. Validation failures are fed back
within existing budgets; exhausted execution failures cannot yield a completed
numerical answer. Model instructions also request checking analytical constraints,
missing values, rounding and evidence. These checks use no labels and do not
constitute proof of analytical correctness. Hard10 artifacts identify policy
`react-verification-v1`; the earlier A2 results remain a separate version.

The proposed A3 planner roadmap is in design.md. A3 is not implemented: the plan
would replace generic working memory with explicit bounded task decomposition,
progress/dependency tracking and evidence references on top of this verified A2.


## A3 planner v1 implemented

A3 is now available via `ReactAgent(..., planning_enabled=True)` and both benchmark
runners' `--architecture A3` option. It shares A2's configured budgets and native
benchmark validation; the DABstep no-op native final validator remains unchanged.
Plan gates check structure, dependencies and successful execution references, not
semantic correctness or actual coverage of every requirement. Planner state is
bounded to eight steps/4,000 characters, created alongside the first execution,
and reset per task. Invalid actions/updates consume the existing call budget.
No extra planner model or call is introduced. Historical memory sections above
are superseded by this explicit-planning implementation. Live A3 evaluation is
still outstanding.

## Planner-v2 refinement

A3 plans now require exactly one final-deliverable step and explicit acceptance
criteria on every step. Completed steps cite successful observations and an exact
quote from their output; pending/blocked repair steps cannot claim completion
quotes. Plans describe the complete route to the answer at initialization. Literal
quote provenance and structural coverage are enforced, while semantic adequacy
remains a model responsibility. All existing budgets and A2 behavior are unchanged.
