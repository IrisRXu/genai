# Build shared memory around verified procedures

**Recommendation: build a small, versioned knowledge store that ReAct and the planned agent can both read, with source-backed rules and tested Python helpers as its first useful contents.** Keep the current question’s plan and execution history separate from this persistent store. Build memory offline from approved source files and development runs, then freeze it during evaluation. This design fits the submitted shared-memory proposal without requiring a vector database, a new agent framework, or concurrent writes. It also tests the central uncertainty directly: whether memory helps ReAct independently, or mainly helps an agent that plans. Published systems support these mechanisms, but their headline scores do not predict the improvement for this project’s model and budget.

Research checked against sources available on December 6, 2026. Recommendations below are adaptations for this repository, not claims that any cited system uses exactly this architecture.

## The strongest evidence favors distilled knowledge and reusable computation

**MemCurrent is a relevant architectural reference.** Databricks reports pass rate increasing from 22.3% without memory to 68.4% with memory, alongside 31% fewer tokens. However, this is a vendor internal benchmark of 114 cases, with rubric-based judging and different agent and memory models. Its ablations are particularly informative: episodic-only memory reaches 35.8%, derived-only memory 66.1%, and both 68.4%. The system combines append-only traces with derived knowledge files, a small initial index, search/fetch tools, and offline consolidation. These results motivate prioritizing derived knowledge while retaining access to evidence; they do not isolate the benefits of schemas, rules, helpers, or lessons on DABstep. [MemCurrent](https://www.databricks.com/blog/memcurrent-designing-persistent-memory-production-agents)

NVIDIA’s DABstep system gives more direct support for **procedural memory expressed as executable helpers**. Its March 2026 account reports 89.95% Hard accuracy using Haiku 4.5 at inference. A heavier learning stage consolidates solutions into a helper library and usage examples; inference receives function signatures. Crucially, the workflow also describes reflection across groups of test questions and feeding discovered patterns into later inference. Its result therefore combines several interventions, including stronger preprocessing models and test-conditioned adaptation. The reported runtime advantage concerns inference, not the total cost of building the library. Borrow reusable helpers, but do not copy that feedback loop into an experiment advertised as frozen, dev-only memory. This is a difference in evaluation protocol, not an allegation of violating leaderboard rules. [NVIDIA’s original account](https://huggingface.co/blog/nvidia/nemo-agent-toolkit-data-explorer-dabstep-1st-place)

Production analytical systems point in the same direction. Snowflake’s Verified Query Repository retrieves trusted question–SQL examples and records verification metadata; its documentation explicitly warns that inaccurate examples can degrade results. Its semantic-model guidance favors focused domains, relevant relationships, metrics, and filters. For Python analysis, the equivalent is a verified computation recipe plus explicit business semantics, rather than an unrestricted archive of past conversations. [Verified Query Repository](https://docs.snowflake.com/en/user-guide/views-semantic/verified-query-repository), [semantic modeling practices](https://docs.snowflake.com/en/user-guide/views-semantic/best-practices-modeling)

Other proposal references support adjacent components. DS-STAR grounds plans and sufficiency checks in file descriptions, code, and execution results; its 45.24% DABstep Hard result is evidence for its full planning-and-verification system, not cross-task memory. Genie’s results combine semantic discovery, parallel thinking, models, and prompt optimization, so they do not establish an independent memory effect. [DS-STAR](https://arxiv.org/html/2509.21825v4), [Genie](https://www.databricks.com/blog/pushing-frontier-data-agents-genie)

The proposal’s **34× verification claim needs correction**. The cited Spark experiment compares procedural PySpark against engine-level declarative dry-run validation: 596 versus 17 executor-seconds. It does not demonstrate comparable savings from an LLM checking Python columns. Describe it as inspiration for measuring pre-execution validation, not an expected speedup. [Spark study](https://www.databricks.com/blog/built-agents-case-spark-declarative-pipelines)

Across general memory systems, the consistent practices are separation of session state from durable knowledge, scoped records, bounded retrieval, and explicit maintenance. LangGraph documents semantic, episodic, and procedural memory; LangMem emphasizes extraction precision, reconciliation, and consolidation. These are useful engineering patterns, not proof of gains on payment analytics. [LangGraph memory](https://docs.langchain.com/oss/python/concepts/memory), [LangMem concepts](https://langchain-ai.github.io/langmem/concepts/conceptual_guide/)

## Share one knowledge snapshot while keeping plans task-local

The repository has progressed beyond the historical “planner proposed” section: [planner.py](/Users/ruoyu/genai/agents/planner.py) and [react.py](/Users/ruoyu/genai/agents/react.py) already implement optional inline planning. This remains a plan-guided single agent, not separate Planner/Coder model roles. [memory.py](/Users/ruoyu/genai/agents/memory.py) is still a placeholder. The [DABstep renderer](/Users/ruoyu/genai/evaluation/dabstep_dataset.py) already supplies the full manual and schema samples. Consequently, memory should improve interpretation, organization, and reuse; it should not be presented as introducing access to previously unavailable source facts.

Use three separate storage boundaries. **Task state** contains the current plan, observations, retrieved IDs, candidate code, and answer; reset it for every question. **Published memory** is an immutable snapshot shared by every role. **The development archive** contains traces and unapproved candidates used by an offline builder. Evaluation traces can be saved for later analysis without becoming retrievable memory during that evaluation.

```mermaid
flowchart LR
    S[Approved data and manual] --> B[Offline memory builder]
    D[Development traces] --> B
    B --> V[Source checks and sandbox tests]
    V --> M[Frozen shared snapshot]
    M --> R[ReAct or Planner / Coder / Verifier]
    Q[Current question and raw inputs] --> R
    R <--> T[Task-local plan and observations]
    R <--> E[Existing Python sandbox]
    R --> A[Evaluation audit log]
```

All roles read the same snapshot through the same interface. A Planner retrieves applicable rules and procedures; a Coder retrieves helper contracts and implementation; a Verifier retrieves source evidence, assumptions, and tests. They can retrieve different records without maintaining divergent knowledge bases. The Router uses current task status. No role publishes durable knowledge during scored evaluation, avoiding write races and cross-question contamination.

The proposed contents are deliberately typed:

| Record type | Useful content | Required evidence |
|---|---|---|
| Data card | Table grain, units, observed uniqueness, join cardinalities, missingness caveats | Reproducible profiling and source hashes; distinguish observed keys from guaranteed keys |
| Domain rule | Atomic business rule, applicability, exceptions | Manual section and supporting examples |
| Helper | Parameterized Python operation, signature, preconditions, limitations | Sandbox tests, dependency versions, permitted development evidence |
| Lesson | Symptom, diagnosed cause, conditional repair, counterexample | Specific execution or source references |
| Episode | Short task/attempt summary with trace pointer | Explicit outcome and evidence status, including failures |

Treat source-derived schema cards as a versioned cache, distinct from learned experience. Databricks’ production memory pipelines deliberately avoid storing readily inspectable schemas and changing live values, favoring durable definitions and procedures. A fixed benchmark can reasonably cache schemas, but that is a project-specific adaptation. [Memory pipeline guidance](https://docs.databricks.com/aws/en/agents/agent-memory/memory-pipelines)

Good first helper candidates include documented range-predicate interpretation, applicable-rule matching, and fee aggregation. Their behavior must follow source semantics, with tests for boundaries, missing values, unmatched inputs, overlapping matches, units, and denominators. A helper should raise an informative error for an unsupported case rather than silently choosing the first match. It must never return an answer keyed to a benchmark question ID.

## Make provenance and retrieval part of the interface

Each record needs a stable ID, type, short retrieval description, tags, applicability conditions, body location, source citations, source hashes, development execution references, validation checks, dependencies, and supersession status. Use explicit states such as `candidate`, `verified`, `conflicted`, and `deprecated`; avoid invented numerical confidence scores. “Verified” must list what was checked. Successful execution, agreement with a permitted development answer, and source-supported semantics are different evidence levels.

A simple layout is sufficient:

```text
memory/snapshots/<snapshot_id>/
  manifest.json
  index.jsonl
  cards/  rules/  helpers/  lessons/  episodes/
memory/candidates/
```

The manifest pins source hashes, approved development IDs, builder/model versions, dependency versions, and validation results. Dependency links allow a changed manual rule to invalidate affected helpers and lessons. Conflicting claims remain quarantined until resolved against authoritative evidence.

Keep the runtime API small:

```python
index(allowed_kinds, max_tokens)
search(query, allowed_kinds, dataset_version, limit)
fetch(ids, allowed_kinds, max_tokens)
```

Inject a compact, category-filtered index initially. Search returns short descriptions and evidence metadata; fetch returns selected content. Start with file/column/tag matching and lexical ranking with deterministic ties. Add embeddings only if development diagnostics show lexical retrieval missing relevant knowledge. Do not introduce an extra LLM query-rewriting call initially. Freeze retrieval limits after a development pilot rather than presenting arbitrary record counts as literature-derived optima.

Record every search, returned ID, fetched record, and context size. Retrieval choices consume model calls when made by the agent, and their context counts toward the shared token budget. This matters under the current tight call limit: a memory system that requires several lookups before every execution can erase its own benefit. Bounded, on-demand loading also follows established context-engineering guidance. [Anthropic context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)

Helper execution requires an explicit integration decision. The [sandbox](/Users/ruoyu/genai/core/sandbox.py) starts a fresh process for each execution and currently allowlists data/document inputs, not arbitrary Python module mounts. Initially, fetch approved helper source and include it in the generated self-contained script. A subsequent improvement is a dedicated read-only mount containing only snapshot-approved modules, with a fixed sandbox import path. Do not import generated helpers in the host process or broadly relax file allowlists. Disabling helper memory must also remove access through that mount.

Keep deterministic answer-evidence checks common across experiment conditions, separate from the additional LLM Verifier. The DABstep validation path should be inspected and completed before claiming parity with DABench’s existing checks. Memory agreement is not independent verification: all roles can confidently reuse the same wrong rule.

## Build memory offline and measure its interaction with planning

The proposed construction lifecycle is **extract, validate, consolidate, publish**. Profile approved data and extract manual-backed rules; run development tasks and archive outcomes; propose reusable helpers and conditional lessons; test candidates; deduplicate and resolve conflicts; then publish a new immutable snapshot. “Dreaming” can be one batch script implementing this process. It does not require another continuously running agent. Raw traces remain available as provenance, while only selected summaries enter retrieval.

Use the same model for memory construction if the claim is a same-model architectural comparison. Otherwise disclose a stronger teacher as an additional intervention. Count extraction, failed candidates, testing, and consolidation costs separately from inference, and show amortized costs for a stated number of questions. Store procedures and definitions rather than stale aggregate answers.

There is a consequential benchmark constraint: the public dataset currently has **450 default questions and only 10 development questions**. DABstep uses quasi-exact matching with type-specific normalization/tolerance, not universal literal string equality. Shared data and manuals are valid inputs, but held-out questions, answers, and traces must not guide memory updates in a frozen evaluation. Already-debugged questions are development evidence. If only public development labels are available locally, a split of those tasks is a small dev holdout, not official test performance. The scoring/submission route must be established before promising large labeled evaluations. [Dataset configuration](https://huggingface.co/datasets/adyen/DABstep/blob/main/README.md), [DABstep paper](https://arxiv.org/html/2506.23719v1)

The central experiment should preserve all four cells:

| Controller | Memory disabled | Same frozen memory enabled |
|---|---|---|
| ReAct | Baseline | Memory alone |
| Plan-guided ReAct | Planning alone | Planning plus memory |

This tests the user’s concern directly. Estimate the interaction as `(planned+memory − planned) − (ReAct+memory − ReAct)`, using paired outcomes on identical questions and reporting uncertainty. A positive point estimate alone is not proof of synergy. A null or negative memory-only result is useful evidence. Keep source access, model, execution semantics, common guards, and whole-system inference budgets fixed. When separate Planner/Coder roles are introduced, label that condition explicitly rather than renaming inline planning as multi-agent orchestration.

Then remove episodic retrieval, data cards, rule prose, helpers, and lessons one at a time; separately remove the LLM Verifier and reduce three trajectories to one. Enforce removals in the index, ranking, fetch, and helper mounts. Keep the original manual and input data accessible. Preserve any common source-schema checks so removing the richer data card does not also remove verification.

**These are runtime access ablations unless snapshots are rebuilt.** Removing rule prose while keeping helpers that implement those rules measures the contribution of that representation, not complete removal of domain knowledge. Removing raw episodes while retaining lessons distilled from them measures direct episode access, not whether past experience mattered. To test a learning source, rebuild without it and invalidate derived descendants using provenance. State this distinction in the report rather than claiming file deletion removes all overlapping knowledge.

Beyond accuracy, report retrieved-record usage, helper calls, memory-harmed cases, structural versus silent errors, latency, tokens, cost per correct answer, and construction cost. DABstep’s 378 Hard tasks derive from 23 core questions, so parameterizations are not independent observations. Use family-aware analysis where a reliable mapping exists; otherwise disclose that dependence and avoid broad generalization claims. [DABstep task construction](https://arxiv.org/html/2506.23719v1)

The implementation order should follow the current failure modes: finish validating planning and the common DABstep evidence guard; add the store and retrieval interface; populate source-backed rules and a few tested helpers; add selected episodes and lessons; then implement batch consolidation and freeze the experiment. This preserves the proposal’s shared-memory objective while letting the evidence determine whether planning makes that memory valuable. No source code or design document was changed as part of this research.
