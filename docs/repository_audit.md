# Repository rubric audit

> Historical review. See the [current tutorial](tutorial.md) and [final results](../reports/inputs/README.md) for updated coverage and reproduction instructions.

Reviewed against the seven GitHub repository criteria on page 8 of the
COMS E6998-007 final project deliverables. This audit applies to the supplied
repository export and the corrections packaged with it.

| Criterion | Evidence and status |
|---|---|
| Organization and readability | Satisfied in the supplied code. The CLI and experiment entry points are under `examples/`. Agent logic lives in `agents/`, model and sandbox interfaces in `core/`, and benchmark loading and scoring in `evaluation/`. The demo calls the shared agent controller. |
| Documentation and maintainability | Updated. The README now points to the current implementation and tutorial. The tutorial distinguishes the runnable CSV CLI from the DABstep benchmark and historical replay tools. Prompts, sandbox policy, and memory-building decisions remain documented next to the implementation or in the design notes. |
| Tests and error handling | Verified offline. The locked environment discovered 131 tests, with 122 passing and 9 skipped after fetching pinned inputs. Eight skips require Docker and one requires local run artifacts. CLI smoke tests use simulated model and sandbox responses and exercise both controllers, allowlisting, and input errors. A real Docker/Vertex regression run remains to be confirmed by the team for this export. |
| Data and reproducibility | Verified for source inputs and run preparation. All seven DABstep context files and the public dev question and label files passed pinned hash checks. The ten-task preparation command completed without inference. The rules-only memory builder worked. The exact historical helper-backed snapshot and per-run manifests are absent from the export. |
| Results and analysis | Partially verified. The snapshot contains the published dev summaries, earlier A1 predictions and diagnosed failures, as well as the full and pilot selection manifests. The added CSV and offline analysis command reproduce the shared aggregate comparison. Regenerating the published tables from raw attempts and replaying task traces require the original run artifacts. No hosted full-benchmark score receipt was supplied. |
| Setup and launch | Updated. The tutorial lists dependencies, Docker requirements, the CLI invocation, the pinned SDK and model, estimated API rates, and a placeholder config. Dependency installation and the offline CLI entry point were verified. No credential files or recognizable private keys or Google API keys were found in the supplied snapshot by filename and pattern checks. Google Cloud credentials remain external. |
| Use and troubleshooting | Updated. The tutorial includes the Titanic sample, expected answer 119, dry-run and experiment commands, resumable output directories, and recovery steps for Docker, credentials, rate limits, and DNS. The notes describe scorer and scope limitations. |

To fully reproduce the historical comparison without rerunning the model,
archive the exact `run_manifest.json`, per-task artifacts and reports from the
published dev and pilot run folders, plus the evaluated memory snapshot with its
manifest. A documented team-controlled download is sufficient if policies or
size make committing raw artifacts impractical. Review those artifacts for
credentials and sensitive content before sharing. A1's published comparison
row (88,233 tokens, nine completions) and the older A1-only row (88,584 tokens,
ten completions) are separate records. Preserve both.

## Verification commands used

```sh
uv sync --locked
uv run python -m unittest discover -s tests -v
uv run python -m scripts.fetch_dabstep --verify-only
uv run python -m examples.run_dabstep --architecture A2 --task-id 5 49 70 1273 1305 1464 1681 1753 1871 2697 --prepare-only
uv run python -m scripts.build_dabstep_memory --rules-only
uv run python -m examples.summarize_dabstep
```

The packaged files are a repository export. A remote GitHub branch and its
permissions were outside the supplied snapshot.
