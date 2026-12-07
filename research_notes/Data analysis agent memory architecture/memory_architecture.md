# Common memory practices and project architecture

## What practices have credible support?

### Takeaway
Separate task-local execution state from persistent knowledge. Use small indexed, scoped records with an explicit extraction, verification, retrieval and revision lifecycle. These patterns have primary-source support; none establishes a guaranteed DABstep improvement for this project's model.

### Cited Findings
- LangGraph distinguishes thread-scoped state from cross-session long-term memory, organizing the latter by namespace. It distinguishes semantic facts, episodic experiences and procedural rules, and allows either hot-path or background writes. This is a taxonomy and engineering pattern, not a benchmark result. [LangChain memory overview](https://docs.langchain.com/oss/python/concepts/memory)
- LangMem represents knowledge as profiles or collections; collection maintenance must reconcile records, and over-extraction harms precision while under-extraction harms recall. It discusses relevance beyond embedding similarity and background consolidation. [LangMem concepts](https://langchain-ai.github.io/langmem/concepts/conceptual_guide/)
- Reflexion saves linguistic feedback in episodic memory to inform later attempts; its evidence covers reasoning, coding and sequential decision-making, not DABstep. Avoid importing its HumanEval percentage as evidence for analytical accuracy. [Reflexion](https://arxiv.org/abs/2303.11366)
- MemGPT manages a hierarchy of in-context and external memory; its original evaluations concern long-document analysis and multi-session conversation, so it chiefly motivates bounded working context and on-demand retrieval here. [MemGPT](https://arxiv.org/abs/2310.08560)
- Memp distills trajectories into detailed procedures and higher-level script-like abstractions, with build/retrieval/update and correction/deprecation. Evaluations are TravelPlanner and ALFWorld, not payment analytics; updated paper lists ACL 2026 Findings. [Memp](https://arxiv.org/abs/2508.06433)
- A 2026 study on ALFWorld/BabyAI finds abstract procedures transfer more reliably than detailed trajectories and negative transfer particularly harms hard cases. This is a working preprint and evidence of a risk, not an effect-size prediction for DABstep. [When Continual Learning Moves to Memory](https://arxiv.org/abs/2604.27003)
- Anthropic recommends minimizing low-signal context and keeping lightweight references for just-in-time loading. This supports bounded retrieval rather than pasting the whole trace archive. [Effective context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
- Anthropic's November 6, 2026 memory article separates transcripts, notes, derived representations and injected context, with offline dreaming to reorganize/check memory against transcripts. Its CL-Bench database experiment supplies correct answers after each question; that feedback regime differs from frozen held-out DABstep evaluation. It reports model-dependent benefits and weak-model failures to read or verify memories. Do not infer that storing more notes or recording only failures always helps. [Components of agent memory](https://www.anthropic.com/research/components-of-agent-memory)
- Letta supports shared blocks and read-only blocks. Its legacy API docs explicitly warn that simultaneous full-block updates are last-write-wins, motivating controlled writes. This supports shared reads without requiring distributed mutable memory. [Letta memory blocks](https://docs.letta.com/v1-sdk/memory/memory-blocks)

### Inferences
- For this project, semantic and executable procedural memory are likelier first investments than indiscriminate raw-trace replay: they target repeated domain interpretation and calculation patterns. This is a design hypothesis, not a proved ranking.
- Build in invalidation, provenance and applicability conditions from the beginning. A plausible lesson without its conditions can propagate an error across every role.
- A file-based implementation is sufficient for a small fixed corpus. Vector retrieval, graph databases, distributed write services and framework migration are unnecessary until measured retrieval failures justify them.

### Gaps
- This research does not show universal gains from memory, nor a DABstep-specific controlled planner-by-memory interaction result. The proposed factorial experiment should measure it.

## How should this integrate with the actual repository?

### Takeaway
Keep planning and persistent memory independently switchable. Contrary to historical design text, the current code already contains the inline planner; persistent memory remains unimplemented. No source changes were made during this research.

### Cited Findings
- Local inspection: `ReactAgent` accepts `planning_enabled`; `agents/planner.py` implements bounded plan validation, execution-reference provenance and plan-completion gating. It remains a plan-guided single agent, not separate Planner/Coder model roles. [react.py](/Users/ruoyu/genai/agents/react.py), [planner.py](/Users/ruoyu/genai/agents/planner.py)
- `memory_enabled=True` currently raises `NotImplementedError`; `agents/memory.py` is a TODO for an older task-local snapshot design. [memory.py](/Users/ruoyu/genai/agents/memory.py)
- DABstep's renderer currently includes the FULL business manual plus file schemas/samples for every task. Therefore a derived card/rule layer is not first access to the manual or schemas: its intervention is organization, validated interpretation, precomputed join/grain knowledge and reuse. Keep raw-source availability equal across comparisons. [dabstep_dataset.py](/Users/ruoyu/genai/evaluation/dabstep_dataset.py)
- The Docker sandbox starts fresh per execution and permits allowlisted CSV/JSON/Markdown inputs, not arbitrary Python module mounts. A persistent helper import needs an explicit infrastructure change; runtime variables will not survive just because memory does. [sandbox.py](/Users/ruoyu/genai/core/sandbox.py)
- DABench has deterministic final-evidence checks. DABstep uses an injected native final validator, so do not claim the same evidence check is universally present without inspecting/implementing that path. [react.py](/Users/ruoyu/genai/agents/react.py)

### Inferences
Recommended design (all following details are proposals):

1. **Task-local state:** plan, current requirements, observations, candidate answers and retrieved IDs. Reset every question. This is not the persistent-memory treatment.
2. **Persistent snapshot:** one versioned directory shared read-only by ReAct and, later, separate Planner/Coder/Verifier roles. No role owns a separate memory copy or changes the snapshot during scored evaluation.
3. **Archive and candidates:** append development traces to an episodic archive; an offline builder produces candidate records, checks them, and publishes a new immutable snapshot. Evaluation traces may be saved for analysis but never consumed to update the current evaluation snapshot.

Proposed categories:

| Kind | Content | Promotion checks |
| --- | --- | --- |
| `data_card` | Tables, grain, candidate/verified keys, units, join cardinalities, missingness caveats | Deterministic profiling; explicit distinction between observed uniqueness and semantic key guarantees |
| `domain_rule` | One atomic rule with applicability and exceptions | Manual section citation and supported boundary examples |
| `helper` | Parameterized Python function, signature, pre/postconditions, limitations | Sandbox tests on synthetic boundaries and development evidence, pinned dependencies |
| `lesson` | Symptom, diagnosed cause, conditional repair, counterexample | Trace/evidence references; never label guesses as facts |
| `episode` | Question summary, actions, results, success/failure status, trace pointer | Preserve factual provenance; success means grading/verification evidence specified, not merely process exit zero |

A new helper should implement a reusable operation, e.g. documented range matching or fee-rule selection, not return a hardcoded answer for a benchmark ID. Unknown syntax, ambiguous matches and violated preconditions should raise descriptive errors rather than silently select the first candidate.

Minimal entry schema:

```json
{
  "id": "rule.capture_delay.range.v1",
  "kind": "domain_rule",
  "title": "Capture delay range matching",
  "summary": "Short retrieval description",
  "body_path": "rules/capture_delay.md",
  "tags": ["capture_delay", "fee_rules", "range"],
  "scope": {"benchmark": "dabstep", "dataset_hash": "...", "manual_hash": "..."},
  "sources": [{"path": "manual.md", "section": "...", "sha256": "..."}],
  "evidence_refs": ["dev_run/.../execution/3"],
  "validation": {"status": "verified", "checks": ["manual_review", "boundary_tests"]},
  "depends_on": [],
  "supersedes": null
}
```

Avoid unsupported numeric confidence scores. Use `candidate`, `verified`, `deprecated`, or `conflicted`, with the actual verification method. A passing test proves only that test's property. For lessons that are merely hypotheses retain candidate status and exclude them from default authoritative retrieval.

Suggested snapshot structure:

```text
memory/snapshots/<snapshot_id>/
  manifest.json       # source hashes, build config, allowed dev IDs, tool/model versions
  index.jsonl        # compact entries and provenance metadata
  cards/
  rules/
  helpers/
  lessons/
  episodes/          # bounded summaries plus trace pointers
memory/candidates/   # offline only, never mounted for evaluation
```

Minimal interface:

```python
class MemoryStore:
    def index(self, allowed_kinds, max_tokens): ...
    def search(self, query, allowed_kinds, dataset_version, limit): ...
    def fetch(self, ids, allowed_kinds, max_tokens): ...

class MemoryBuilder:  # offline, not an inference tool
    def extract(self, approved_dev_traces, source_manifest): ...
    def validate(self, candidates): ...
    def consolidate(self, verified_entries): ...
    def publish(self): ...
```

Runtime retrieval: inject a compact filtered index at task start; provide `memory_search` and `memory_fetch` actions, returning bounded content with IDs and conditions. Start with exact column/file/tag matching and lexical search, deterministic tie-breaks, and strict version/category filters. Do not add a separate LLM query rewriter initially. Retrieval actions consume a model call when chosen; their returned context tokens count to the common budget. Initial automatic retrieval, if used, must be identical across planner-on/off treatments. Freeze retrieval parameters on dev, log requested/returned IDs and byte/token bounds.

Helpers can initially be fetched as source and copied into a self-contained execution script, compatible with the existing sandbox. A more reliable second step is a dedicated read-only mount of snapshot-approved modules, with no host import execution and explicit category enforcement. Do not bypass sandbox allowlists by simply adding arbitrary `.py` inputs.

Role-specific use, common store: Planner retrieves applicable procedures and scope; Coder fetches helper contracts/source and rules; Verifier retrieves provenance, constraints, and tests. They may receive different retrieved views but all are pinned to the same snapshot. Router uses task-local status. Separate roles need not run in parallel or require a distributed database.

Keep a common deterministic evidence-consistency guard for all architectures, distinct from the separately ablated LLM Verifier. Memory does not establish the final answer's correctness, and an LLM Verifier agreeing with a wrong stored rule is not independent validation.

### Gaps
- Proposed retrieval token caps, number of records and helper count need development measurements. Do not present arbitrary values as literature-derived optima.
- No live run or tests were performed for this research. Current code may be changing concurrently.

## How should the memory contribution be measured?

### Takeaway
A 2×2 planning-by-memory comparison directly tests the user's worry that memory only helps with planning. Removal ablations then explain individual memory channels, but cannot automatically isolate all information stored redundantly across categories.

### Cited Findings
- Current design records wasted exploration, incomplete calculations and manual-semantics errors as distinct observed failure modes. These motivate different interventions rather than assuming every failure is solved by a planner. [design.md](/Users/ruoyu/genai/design.md)
- The limited-context negative-transfer study gives a concrete reason to include memory-harmed examples and retrieval diagnostics, not just average improvements. [Experience reuse study](https://arxiv.org/abs/2604.27003)

### Inferences
Core conditions: ReAct; ReAct+memory; plan-guided ReAct; plan-guided ReAct+memory. Later replace or add a clearly named multi-agent Planner/Coder condition. Keep same underlying model, source access, execution semantics, common evidence guard and total inference budget. Report whole-system aggregate tokens including planning, retrieval, verification and parallel candidates; separately report offline memory-build/test/consolidation cost, and its amortization across evaluated questions.

Estimate the interaction as `(accuracy(P+M)-accuracy(P)) - (accuracy(R+M)-accuracy(R))`, with paired uncertainty over the same questions; a positive estimate alone is not proof without uncertainty. Repeat stochastic trials if affordable and keep trial identities. A memory-only null result is meaningful evidence, not a reason to omit that cell.

Required component removals: episodic retrieval, cards, rules, helpers, lessons; later LLM Verifier and three-to-one trajectory sampling. Apply category filtering before index construction, ranking, fetch and helper mounting. Keep the original manual/data accessible. Filter explicitly returned references/dependency content as needed so a disabled helper cannot still be imported.

Important qualification: removing episodic retrieval at inference while keeping lessons/helpers distilled from episodes measures direct episodic access, not whether experience contributed during construction. Removing a rule file while the same rule is encoded in a helper similarly measures representation/access-channel contribution. State these estimands explicitly. To measure information-source contribution, rebuild snapshots without that source and remove derived descendants according to provenance; that is a separate, more expensive build-time ablation. Do not claim simple file deletion fully removes knowledge.

Keep data-card-based preexecution checks fixed or ablated separately: if `-data_card` also disables verification, the two effects are confounded. A generic source-schema guard can be common to all arms, while the richer derived semantic card is the memory treatment. Do not claim the common guard validates joins/denominators.

Freeze snapshots, source hashes, dev IDs, prompts and retrieval configuration before held-out evaluation. Build from a dedicated memory-development subset; tasks already inspected/tuned are development cases. Public dev labels may supply offline feedback if explicitly disclosed; never expose held-out labels or test answers to extraction. If only public dev is evaluable locally, partition it into memory-build and held-out evaluation and call the result a dev holdout, not the official test leaderboard.

Additional diagnostics: retrieval coverage, number and tokens of fetched records, helpers actually called, rule-applicability failures, wrong-memory/irrelevant-memory cases, lookup versus execution failures, and tasks rescued or harmed. These complement accuracy/cost and explain why planner-memory synergy might or might not occur.

Implementation priority: finish current planning path and common DABstep evidence guard; add store/index/search/fetch; build verified cards/rules/helpers; add selected episodic retrieval and conditional lessons; implement simple offline consolidation; freeze and run four-cell comparison, then removals. No framework migration is needed.

### Gaps
- Whether a shared memory layer materially improves this model under the current tight call budget is an experimental question. A retrieval tool may consume calls that would otherwise execute; initial index usefulness and retrieval efficiency therefore need a dev pilot.
