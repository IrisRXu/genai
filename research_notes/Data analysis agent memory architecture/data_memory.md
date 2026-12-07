# Data analysis memory and benchmark practice

## What does NVIDIA actually demonstrate?

### Takeaway
NVIDIA provides unusually relevant evidence for reusable procedural memory on DABstep, but its reported system is not a controlled same-model, frozen-dev-memory experiment. Use it as architectural inspiration, not an expected effect size.

### Cited Findings
- NVIDIA's March 13, 2026 account reports 89.95% Hard accuracy with Haiku 4.5 inference versus 66.93% for Claude Code with Opus 4.5, and 20 seconds versus 10 minutes per task. Its learning stage uses heavyweight models, dev questions and ground-truth feedback to consolidate scripts into `helper.py` plus usage examples; inference receives function signatures rather than implementation bodies. Its offline reflection stage explicitly compares solutions across groups of similar test questions and feeds extracted patterns, edge cases and pitfalls into future inference prompts. Thus the 30× runtime claim describes inference, not the full amortized learning/reflection cost. The blog also labels scoring exact-text match, whereas the benchmark's own paper specifies quasi-exact matching with normalization/tolerance; prefer the benchmark's specification. [NVIDIA original article](https://huggingface.co/blog/nvidia/nemo-agent-toolkit-data-explorer-dabstep-1st-place)

### Inferences
- The helper library is procedural memory: durable computation logic reused across tasks. Its benefits plausibly include fewer opportunities to regenerate flawed joins and business rules, fewer exploratory executions, and shorter contexts.
- ReAct does not inherently require a separate Planner to use such helpers. A planner can improve selection/composition, but the memory-alone condition remains a meaningful experiment.
- A same-model study should generate memory using the same model, or disclose teacher-model preprocessing as an additional treatment. Track construction and consolidation costs separately from per-question inference and amortize them over stated query volumes.
- For the user's clean frozen-dev design, DO NOT copy NVIDIA's described test-question group-consistency feedback loop. Calling a reviewer unsupervised does not make test-conditioned prompt updates independent evaluation. This is a protocol distinction, not an allegation that NVIDIA violated leaderboard rules.

### Gaps
- The blog does not isolate gains from helper memory, model changes, preprocessing, examples, or test-conditioned reflection. It does not provide a full memory-only ablation or an end-to-end amortized cost comparison. I did not locate a dedicated public implementation proving every detail of the DABstep solution.
- The article's first-place claim is historical, not proof of current December 2026 leaderboard leadership.

## What does DABstep permit us to infer and evaluate?

### Takeaway
Task answers must be held out, but shared input tables/manuals are legitimate agent context. A small labeled dev split supports memory construction; closely related question templates make generalization claims and confidence intervals more delicate.

### Cited Findings
- The paper describes 450 questions derived from 95 core questions; 378 Hard questions derive from only 23 core questions. Inputs include CSV/JSON and domain documentation. Official evaluation uses quasi-exact matching with type-specific normalization/tolerance, with hidden test ground truths and a smaller public developer set containing answers. [DABstep paper, sections 3.1–3.3](https://arxiv.org/html/2506.23719v1)
- The current task viewer reports 460 rows across two splits and 450 in `default`. The repository configuration separately identifies `default` and `dev`, supporting 10 dev rows. [Dataset viewer](https://huggingface.co/datasets/adyen/DABstep), [Dataset configuration](https://huggingface.co/datasets/adyen/DABstep/blob/main/README.md)
- The public leaderboard says validation requests are closed ahead of DABstep-v2; the unvalidated leaderboard remains open for scores. Do not promise a newly validated leaderboard entry. [Official leaderboard](https://adyen-dabstep.hf.space/)

### Inferences
- Permit source-grounded schema profiling and manual extraction from the common input corpus: those files are available to all agent conditions. Freeze hashes and expose the same original inputs in memory-off conditions.
- Prohibit held-out question/answer/trace-derived memory updates during scored evaluation. Even without answer labels, revising prompts from test-question patterns is test-conditioned adaptation; if studied, label it separately.
- Raw answer lookup is not the intended reusable memory. Keep reusable formulas, parameterized procedures, field semantics, observed failure patterns and validated functions, with dev provenance. Treat already-debugged cases as development rather than fresh evidence.
- Since only 10 labeled dev tasks exist, do not recommend dozens of distinct labeled dev-only learning/validation tasks without addressing the shortage. For held-out evaluation, use official scoring on preselected default questions, or explicitly partition scarce dev tasks and accept low power. Avoid treating a tiny tuned dev score as official benchmark accuracy.
- Repeated parameterizations are correlated. Report per-family outcomes when a reliable family mapping exists; consider family-clustered uncertainty. Otherwise disclose dependence and restrict claims to this shared corpus, not arbitrary new datasets.

### Gaps
- The default split's hidden answers cannot be reconstructed from public docs. The chosen scoring/submission workflow needs local implementation review before promising per-task official feedback or a particular submission quota.

## What practices from production analytical agents transfer?

### Takeaway
Curated semantic definitions and verified computation examples are more directly relevant than an unrestricted chat-history vector store. Provenance, verification, focused retrieval, and regression evaluation are central.

### Cited Findings
- Snowflake's Verified Query Repository stores natural-language questions with trusted SQL, optional verification time and verifier identity, and retrieves relevant queries for similar questions. Its docs warn that inaccurate examples can worsen performance. [VQR documentation](https://docs.snowflake.com/en/user-guide/views-semantic/verified-query-repository)
- Snowflake's May 6, 2026 engineering account derives semantic definitions from existing artifacts and query history, distinguishes consensus from frequency, records confidence and conflicting evidence, and seeks to transfer verified-example knowledge into metrics, filters and instructions. [Semantic view engineering](https://www.snowflake.com/en/blog/engineering/how-to-build-semantic-view/)
- Its modeling guidance recommends domain-focused semantic views, relevant columns, relationships, metrics/filters, and incremental development. [Modeling best practices](https://docs.snowflake.com/en/user-guide/views-semantic/best-practices-modeling)
- In evaluations Snowflake removes selected verified queries from the temporary model used to generate SQL; other reference queries remain. A query is either evaluation ground truth or runtime guidance for that run. [Evaluation documentation](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst-evaluations)

### Inferences
- Proposed minimal shared store: typed records for schema/join facts, source-backed domain rules, parameterized helpers plus tests, failure lessons, and episodic dev traces. Use files/JSON with a small generated index first; no vector database is necessary for this tiny corpus.
- Every derived record should carry an ID, kind, concise description, relevant entities/columns, source file/hash/section or dev execution ID, validation status, dependencies, and version. Helpers additionally need signature, prerequisites, explicit behavior for missing/unmatched inputs, tests and environment dependency versions.
- Verification has levels: schema existence; manual-supported semantic rule; successful execution; invariant/property tests; agreement with permitted dev answers. Do not collapse all levels to one Boolean `verified`: execution success alone does not establish semantic correctness.
- Suggested helper candidates are generic range-predicate interpretation, applicable-rule matching, fee computation, and controlled aggregation. Their semantics must come from the manual and independent examples, not benchmark-specific answer constants. Test boundaries, wildcards/nulls, overlapping matches, unmatched rows, units and denominators.
- A memory search returns short metadata/snippets, followed by explicit fetch. Mount validated helper code read-only in the existing sandbox, so the same execution tool can import it; load signatures/docs into prompts, not every implementation. Memory-off must remove imports/mounts as well as retrieval.
- Keep Planner task state separate from durable memory. All roles read the same frozen snapshot; Planner selects rules/helpers, Coder executes, Verifier checks source claims and computation evidence. Current-run plans, observations and candidate code belong to task-local state.
- On dev batches only, append traces, propose candidates, deduplicate and validate, then publish a versioned snapshot. Failed or unverified candidates remain quarantined. Evaluation may append audit logs but cannot publish new memory. This enables deterministic reproduction and removes role write conflicts.
- Memory-type ablations need clear semantics. Disabling retrieval of rule prose while retaining helpers embodying the rules measures representation availability, not removal of all learned domain knowledge. Likewise removing raw episodes while retaining previously distilled lessons measures online access to episodes, not whether episodes mattered to construction. State these narrower causal questions or rebuild snapshots when studying learning-source contribution.

### Gaps
- Snowflake's SQL semantic-layer practice supports design choices but does not quantify expected Python/DABstep gains. These recommendations are adaptations, not claims that its system is identical to the proposed project.
