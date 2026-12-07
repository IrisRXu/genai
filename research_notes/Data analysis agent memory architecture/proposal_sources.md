# Proposal source verification and memory implications

## Does MemCurrent support the proposed persistent memory layer?

### Takeaway
The reference and headline statistics are verified, but they describe an internal enterprise-memory benchmark rather than DABstep. Its strongest applicable lesson is selective derived knowledge with access to raw evidence, not retaining every trace in the prompt.

### Cited Findings
- The October 20, 2026 MemCurrent post reports 22.3% to 68.4% pass rate, 31% fewer tokens, and 26% lower latency. The internal benchmark has 114 cases from 29 users and 2,233 history sessions; results average three repeats, use rubric-based judging, and use different agent and memory models. These are vendor-reported results, not controlled evidence for this project's model or benchmark. [MemCurrent](https://www.databricks.com/blog/memcurrent-designing-persistent-memory-production-agents)
- Its architecture logs append-only episodic traces, maintains derived knowledge as files, injects a small index initially, and exposes search/fetch tools. Offline consolidation deduplicates, resolves conflicts, and restructures entries; online writing handles immediate explicit corrections. Ablations report no memory 22.3%, episodic only 35.8%, derived only 66.1%, both 68.4%. Offline extraction alone beats online extraction alone, 63.5% versus 53.9%. [MemCurrent](https://www.databricks.com/blog/memcurrent-designing-persistent-memory-production-agents)
- Current product documentation separates session history from durable memory. Entries have content, retrieval descriptions, actor/session namespaces, and filesystem-like paths. Listing and ranked natural-language search are supported. [Agent memory documentation](https://docs.databricks.com/aws/en/agents/agent-memory/managed-memory)
- Memory pipelines extract durable facts, merge overlaps, maintain bounded entries, and checkpoint progress. They retain authoritative sources, metric definitions, terminology, corrections, and procedures. They deliberately skip changing live values and readily inspectable schemas, storing how to compute values instead. [Memory pipelines documentation](https://docs.databricks.com/aws/en/agents/agent-memory/memory-pipelines)

### Inferences
- Proposed adaptation: use dataset-versioned schema caches separately from learned domain memory. The proposal's data card is reasonable for fixed benchmark assets, but should not be described as identical to Databricks' durable-memory policy.
- Prioritize derived rules/workflows and tested helpers; make raw episodes a fallback. Use a frozen snapshot for evaluation and an offline dev-only builder. This is an experimental adaptation, not a claim that MemCurrent itself freezes memory.
- Never promote runtime success to semantic correctness. Store source references, evidence status, and validation results; decline conflicting updates rather than overwriting authoritative rules.

### Gaps
- No independent reproduction of the internal MemCurrent benchmark was established. No evidence here determines a best retrieval algorithm or optimal context budget for DABstep.
- The causal effect of each derived-memory category is not isolated by the cited MemCurrent ablations.

## What do Genie and Spark actually establish?

### Takeaway
Genie supports semantic asset discovery and parallel candidate investigation. The Spark result supports cheap structural validation in a declarative engine, not a 34x speedup from an LLM checking arbitrary Python.

### Cited Findings
- The May 8, 2026 Genie post describes deriving semantic context from enterprise assets, searching multiple indices with metadata, and combining multiple trajectories. It reports an internal benchmark improvement from 32% to above 90% for a collection of techniques including specialized search, parallel thinking, multiple models, and optimized prompts. Parallel thinking itself adds token and latency overhead; the reported aggregate cost reductions also involve other optimizations. [Genie](https://www.databricks.com/blog/pushing-frontier-data-agents-genie)
- The October 23, 2026 Spark study compares procedural PySpark and Spark Declarative Pipelines over 22 tasks, 12 input variants each, and 528 builds, using Opus 4.8. It reports 596 versus 17 executor-seconds, with declarative dry runs detecting structural failures before cluster execution. Its validation resolves columns, dependencies, and graph ordering; silent semantic errors remain distinct. [Spark study](https://www.databricks.com/blog/built-agents-case-spark-declarative-pipelines)

### Inferences
- The proposal's three-candidate implementation is a reasonable chosen configuration, but these sources do not establish that exactly three is optimal.
- Keep source discovery, persistent memory, planning, verification, and parallel sampling as distinct interventions. Their joint product results cannot establish each one's independent benefit.
- A schema-aware verifier can use a data card, but Python's dynamic column construction prevents blanket guarantees that every reference can be resolved statically. Mark uncertain checks as unknown; preserve execution and semantic checks.
- Suggested correction to proposal wording: “Inspired by Spark's savings from engine-level pre-execution validation, we test whether schema checks reduce wasted execution in our Python agent.”

### Gaps
- No basis found for transferring Spark's 34x figure to this project's Python sandbox or LLM verifier.
- Genie is vendor-reported internal evidence, not a DABstep leaderboard result or a persistent-memory ablation.

## How should DS-STAR inform planning and shared memory?

### Takeaway
DS-STAR is a strong planning-and-verification reference, but it is not evidence for cross-task persistent memory. Its reusable file descriptions suggest useful inputs to both planner and coder.

### Cited Findings
- The proposal's title is correct for the September 26, 2025 v1. The latest v4 is February 24, 2026 and titled “DS-STAR: Data Science Agent for Solving Diverse Tasks across Heterogeneous Formats and Open-Ended Queries.” [Version history](https://arxiv.org/abs/2509.21825)
- DS-STAR creates file descriptions from executed inspection scripts, begins with an executable plan step, implements cumulative plans, and judges sufficiency using the question, plan, code, and execution output. The router appends steps or backtracks; schema-rich descriptions also assist debugging. It uses embedding retrieval for file descriptions when file counts are large. Its DABstep Hard score is 45.24% with Gemini-2.5-Pro. The described framework does not present a cross-task learned-memory intervention. [DS-STAR v4](https://arxiv.org/html/2509.21825v4)
- In v1, removing the analyzer reduces Hard accuracy from 45.24% to 26.98%; removing the router gives 39.95%. These ablations support the combined system's data-understanding and adaptive-control components, not a conclusion that plan text alone provides the improvement. [DS-STAR v1](https://arxiv.org/html/2509.21825v1)

### Inferences
- In this project, planner and coder should consume the same frozen knowledge snapshot through one retrieval API. Task-local plan/progress state should remain separate from persistent knowledge and episodic archives.
- Add memory citations to plan steps and helper dependencies to code, enabling the verifier to inspect the exact evidence used. This is a proposed extension rather than DS-STAR's documented mechanism.
- The controlled 2x2 comparison (ReAct/planned agent × memory off/on) tests whether planning changes memory's value. Avoid calling an inline plan-state variant a faithful reproduction of DS-STAR's multi-role architecture.

### Gaps
- No experiment in the cited DS-STAR material isolates persistent memory, memory/planning interaction, or independent trajectory contamination through shared mutable memory.

Source-use note for synthesis: retrieved pages carry 200-word per-source summarization limits. Keep the final report's MemCurrent-specific account concise (approximately 170 words covers its mechanics, central figures, and limitations); use separate product documentation for additional storage/pipeline implementation facts. Do not reproduce all of these notes verbatim alongside another lengthy account of the same sources.
