# DABstep demo guide

## Rehearse the walkthrough

Use the saved case first. From the repository root, run this command. It reads a recorded trace and makes no network or Docker calls.

```sh
.venv/bin/python -m examples.demo_trace --task-id 1464
```

Point out the empty-list condition in the plan, the successful Python execution, and the verifier’s actual verdict. The trace preview abbreviates long output. The full ordered answer is preserved in the artifact. A4 with memory had already solved this case. For an example of misplaced verifier confidence, replay task 1753. The independent review accepted an incorrect result.

For the live A5 demonstration, run the following in the same environment used for the experiment. It creates a new timestamped run and uses up to six paid calls. A new output directory ensures it really runs. If the network or provider fails, return to the saved trace. To demonstrate the highest dev accuracy condition, change A5 to A2 and use task 1681.

```sh
.venv/bin/python -m examples.run_dabstep --architecture A5 --task-id 1464 \
  --memory-snapshot memory/snapshots/8a81ba1299d9555c990083a29eb77d8da3c37b966ea7da1ec3fe12387dbec65e \
  --sandbox-image sha256:cff02fef8d28dac9b9aad96ef61d75ec4dedff4a0a6262ddd2738a66fbaf1db7
```

## Explain the controls

- A1 used the saved one-shot results. The later ReAct evidence-policy change does not apply to A1. The model, baseline prompt, sandbox, task input and baseline implementation are unchanged.
- The snapshot manifest records no development task IDs, model calls, or task traces. The source assets include manual-derived rules and reviewed helper source. Development failures influenced which behaviors were investigated, so treat the ten scores as development results. The public default split also contains dev IDs.
- Planner and coder receive the task packet, memory index and prefetched records. The coder can spend a call to retrieve more. The verifier receives its own context, including memory records already exposed, the plan, latest script and bounded execution result. Memory is read-only. This version has no automatic helper imports.
- The six-call ceiling is shared across roles. Every accepted A5 candidate also passed the execution-evidence check. In this dev run the semantic verifier accepted all seven candidates that reached it. Five of those seven were incorrect. None triggered repair. Three runs ended earlier, two without a supported candidate and one with an execution failure. The repair path is covered by mock tests.
- No hosted rank or accuracy follows from a partial default-split run. The 30 pilot questions were selected for manipulation and exclude dev IDs. The remaining 420 restore full default-split coverage.

## After the budget is confirmed

Run each remaining selection in a separate persistent directory. Use the same image and, for memory conditions, the same snapshot as in the live command. For example, the A1 expansion and local assembly are:

```sh
.venv/bin/python -m examples.run_dabstep --architecture A1 \
  --selection experiments/dabstep_remaining420.json --output-dir result/dabstep/expand-A1 \
  --sandbox-image sha256:cff02fef8d28dac9b9aad96ef61d75ec4dedff4a0a6262ddd2738a66fbaf1db7
.venv/bin/python -m examples.assemble_dabstep A1 result/dabstep/expand-A1 result/dabstep/submission-A1.jsonl
```

Repeat in order for A2, A2+memory, A4, and A4+memory, with unique output directories. Pass the base architecture and optional memory flag to the runner. Pass the full condition name to assembly. A matching runner manifest resumes missing tasks. The assembler requires exactly 450 distinct expected IDs; attach the resulting JSONL to the official submission form. Preserve the hosted receipt and results before using them in slides. Incomplete local coverage is never reported as an official accuracy.

The prioritized expansion uses one A1 worker and two workers each for A2 + memory and A4 + memory. To inspect local progress without contacting the provider, run `.venv/bin/python -m examples.demo_progress`. The `examples.demo_expand` driver creates the validated `submission.jsonl` in each condition directory after it completes. Restart that driver with the original worker count to resume after an interruption. Files remain local for the presenter to upload.
