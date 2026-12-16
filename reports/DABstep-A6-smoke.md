# Multi-agent smoke test on the ten public DABstep cases

We used the pinned DABstep scorer, Gemini 3.5 Flash-Lite, the same memory snapshot (`8a81ba1`) and Docker image (`cff02fef8`). The development questions informed both revisions. These are single runs, unsuitable for estimating hidden accuracy or attributing a change to one component.

| Setup with memory | Easy | Hard | Correct | Completed | Model calls | Tokens | Serial seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| ReAct | 1/3 | 3/7 | 4/10 | 10/10 | 32 | 528,614 | 110 |
| Planner + ReAct | 1/3 | 2/7 | 3/10 | 7/10 | 40 | 604,000 | 133 |
| Planner + coder + semantic review | 1/3 | 1/7 | 2/10 | 7/10 | 47 | 712,371 | 148 |
| Independent scripts, free-text brief | 1/3 | 1/7 | 2/10 | 9/10 | 54 | 585,588 | 199 |
| Independent scripts, structured brief | 1/3 | 3/7 | 4/10 | 8/10 | 53 | 573,103 | 191 |

## How the revised agent works

The domain agent specifies a metric, population, sources, rules and missing information. A planner uses that specification to guide a coder. A separate verifier writes a second script without seeing the brief, plan or first script. Both branches share the same model, documentation, data profile and read-only memory, so they can make correlated mistakes. Each script executes in a fresh Docker process.

Exact string agreement ends the task. The controller retries failed branches with their own feedback. On disagreement, an adjudicator can choose a supported execution or run a revised calculation. If the six-call budget expires, the controller prefers a successful coder result, then a successful verifier result. The run records the selected role and execution step. Without valid execution evidence the task fails.

## Structured brief run by task

| Task | Correct | Model calls | Executions | Decision | Selected execution |
|---|---|---:|---:|---|---|
| 5 | Yes | 5 | 3 | Independent executions agree | coder |
| 49 | No | 4 | 2 | Independent executions agree | coder |
| 70 | No | 5 | 2 | Selected supported execution after disagreement | verifier |
| 1273 | Yes | 5 | 2 | Selected supported execution after disagreement | coder |
| 1305 | No | 6 | 4 | Budget reached without agreement | coder |
| 1464 | Yes | 4 | 2 | Independent executions agree | coder |
| 1681 | Yes | 6 | 4 | Budget reached without agreement | verifier |
| 1753 | No | 6 | 4 | No supported execution within budget | — |
| 1871 | No | 6 | 4 | No supported execution within budget | — |
| 2697 | No | 6 | 4 | Budget reached without agreement | verifier |

## What changed and where the system failed

The initial implementation run stopped after seven checkpoints. We excluded those checkpoints from both complete runs. In the first complete run the domain agent could return a bare answer in its free-text field. The revised version withholds solver formatting guidelines from that agent and validates its structured output. All ten revised traces contained a valid brief. The controller also made the instructions about hypothetical quotes and preloaded helpers more explicit. The two additional correct cases were 1273 and 1681.

We rescored the successful branch outputs after the run. The coder had four correct answers and the verifier had three. At least one branch was right on five tasks. The final answer was right on four. These are diagnostics on the same traces. An independent coder-only run could allocate the remaining calls differently.

- **49.** Both scripts chose the Netherlands. The Netherlands leads by fraudulent transaction count, while Belgium leads by fraudulent volume divided by total volume (12.27% versus 12.18%). Agreement missed an ambiguity the domain agent had flagged.
- **70.** The coder correctly returned `Not Applicable`. The adjudicator chose the verifier's `yes` by treating a fee tier as evidence of a fine, despite the brief explicitly flagging the missing policy.
- **1273.** The adjudicator correctly retained the coder's result. Including null credit flags yielded 144 matching rules and EUR 0.120132. Filtering strictly for true yielded 123 rules and EUR 0.117667.
- **1305.** The coder required unspecified attributes to be null and found zero rules. The verifier misused the range helper and never produced a valid alternative.
- **1681.** The verifier recovered the ten IDs after the coder failed. This was the one correct answer contributed exclusively by the verifier.
- **1753 and 1871.** Syntax errors and incorrect calls to the range helper exhausted the retry budget. Both tasks ended without answers.
- **2697.** The verifier returned a card scheme where the question asked for an ACI. The coder produced no supported alternative.

The revised system tied ReAct with memory, gaining task 1273 and losing 1305. It used 21 more model calls and about 81 more seconds. Before using the remaining full run, prioritize validating the fee helper interface and requiring explicit policy evidence when the adjudicator overrides an unsupported-answer decision.

## Reproduction

The saved artifacts are in `result/dabstep/demo-A6-memory-v2` and `result/dabstep/demo-A6-memory-v3`. To run the current version in a fresh directory, use the following command from the repository root. This incurs Vertex usage.

```sh
.venv/bin/python -m examples.run_dabstep --architecture A6 --memory-snapshot memory/snapshots/8a81ba1299d9555c990083a29eb77d8da3c37b966ea7da1ec3fe12387dbec65e --task-id 5 49 70 1273 1305 1464 1681 1753 1871 2697 --sandbox-image sha256:cff02fef8d28dac9b9aad96ef61d75ec4dedff4a0a6262ddd2738a66fbaf1db7
```

## Follow-up with domain tools

With `--domain-tools` enabled, the controller retrieves relevant function descriptions from the question. Both independent branches can call the same local functions in Python. The library is versioned separately from the frozen memory snapshot. This comparison changes tool access and prompt context together.

| A6 with structured brief and memory | Easy | Hard | Correct | Completed | Calls | Executions | Tokens | Serial seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Predicate helpers | 1/3 | 3/7 | 4/10 | 8/10 | 53 | 31 | 573,103 | 191.5 |
| Domain tools | 2/3 | 6/7 | 8/10 | 10/10 | 47 | 23 | 499,838 | 97.6 |

All ten final answers matched a successful recorded execution. Eight tasks logged at least one domain function call. Newly correct cases were 70, 1305, 1753 and 1871. Both scripts used the same fee matcher on 1753 and 1871, so agreement cannot independently validate its assumptions. The public cases informed tool design. The 40 percentage point difference is descriptive and should be checked on unseen cases.

- On 49, both scripts again chose the Netherlands. The ambiguity between fraud totals and rates remains.
- On 2697, the coder grouped by card scheme and ACI, then minimized over groups with no matching fees as if they cost zero. The verifier returned an empty comparison. The question asks for an ACI but the format example names a card scheme. A cost comparison needs both a clear unit of analysis and a policy for unmatched transactions.

Artifacts are under `result/dabstep/demo-A6-memory-tools-v1`. To reproduce the tool condition, append `--domain-tools` to the command above.
