# Data analysis agent comparison

Starter scaffold for A1 (single-shot), A2 (ReAct), and A3 (ReAct + memory).
See [design.md](design.md) and [spec.md](spec.md) for decisions and scope.

## Starter checks

Python 3.11+; no third-party dependencies needed for these checks:

```sh
python3 -m unittest discover -s tests -v
```

`core/schemas.py` defines the shared contracts and strict model-action parser.
`agents/prompts.py` renders identical benchmark context without labels.
The LLM and sandbox are protocols; agent runs deliberately raise
`NotImplementedError`. Evaluation modules identify their implementation tasks.
This scaffold does not run Gemini, execute generated code, or score a benchmark.

## Ownership

- Person 1: shared contracts, Vertex client, Docker sandbox, A1, dependency pins.
- Person 2: A2 controller and optional A3 memory; shared prompt coordination.
- Person 3: benchmark loader, scorer, runner, metrics and pilot manifest.

`config.json` has the confirmed model and proposed budgets. Generation settings,
retries, timeouts and spending caps must be settled before experiments. The pilot
manifest is intentionally empty and unfrozen. Dockerfile and SDK/library pins
will be added with the real sandbox/client implementation, not guessed here.

`ExecutionResult` records one Python execution. `ModelResponse` records one model
attempt and provider usage. `AgentResult` aggregates a task's usage, elapsed time,
call counts and ordered traces. Correctness belongs exclusively to evaluation.
Unknown token counts/costs remain null. Store richer results separately from
DABench-compatible `id`/`response` exports, one prediction file per architecture
and trial. Failed predictions export empty responses and must still be scored.
