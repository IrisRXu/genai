# Live CSV question demo

From the repository root, use the same environment, Google Cloud credentials,
and Docker image as the benchmark runners. Start Docker Desktop and run the
benchmarks' `examples.check_vertex` command first if needed.

## Interactive

```sh
uv run python -m examples.ask_csv --architecture A3 --csv data/dabench/da-dev-tables/titanic.csv
```

When prompted, enter:

- Question — How many passengers in third class survived?
- Constraints — Count rows with Pclass equal to 3 and Survived equal to 1. Return a whole number.

The CSV contains 119 matching records. The agent receives the question and
constraints and calculates its answer live. The CSV comes from the repository's
bundled data. This custom query runs independently of the benchmark question
IDs and scorer.

## Scripted or offline preparation

```sh
uv run python -m examples.ask_csv \
  --csv data/dabench/da-dev-tables/titanic.csv \
  --question "How many passengers in third class survived?" \
  --constraints "Count rows with Pclass equal to 3 and Survived equal to 1."
```

Add `--prepare-only` to print the assembled task packet without Docker or
Gemini. Use `--architecture A2` for ReAct without planning. Add multiple
`--csv PATH` flags to allow joins or comparisons. Use distinct basenames
and refer to those names in the question or constraints.

The live model can receive CSV headers, the first five rows, inferred types, and
subsequent execution output. Use data you can share with Vertex AI. Docker
mounts only the selected CSVs, read-only. The CLI uses no benchmark labels and
shows the agent's computed answer, execution count, model call count and elapsed
time. Its evidence check requires that the final answer match an actual script
output. Analytical correctness still depends on the generated calculation.
