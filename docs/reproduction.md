# Experiment setup, validation and troubleshooting

## Environment

From the repository root, use Python 3.11+ and `uv sync --locked`. The host SDK
and transitive dependencies are frozen in `uv.lock`; analytical packages live
in the Docker image, pinned separately in `sandbox-requirements.txt`. The image
uses a digest-pinned Python base. Do not install sandbox packages on the host
as a substitute for Docker isolation. No environment variables containing API
keys are required: live inference uses external Google Application Default
Credentials (`gcloud auth application-default login`). Project, location, model,
timeouts and budgets are in `config.json`.

Minimal offline checks also work with `python3 -m unittest discover -s tests -v`;
SDK checks skip if the pinned dependency is unavailable. CI runs the locked
environment on Python 3.11 and 3.12. No CI step requests model inference.

## Reproduce analysis from a fresh checkout

```sh
uv run --locked python -m scripts.analyze_report reports/dabstep_a1_dev10_20261207.json
uv run --locked python -m unittest tests.test_analysis tests.test_hard10_runner tests.test_memory_runner -v
```

The analyzer emits CSV from committed per-task scores, with failed attempts in
the denominator, distinct completion and accuracy, call counts, token coverage
and summed latency. It does not rerun the model or validate missing raw traces.
It processes each report in linear time and groups each task once. It requires
scored DABstep reports; unscored default-split runs are deliberately rejected.

The historical first A1 dev10 report yields 3/10 correct and 10/10 completed,
88,584 tokens and 63.59 seconds summed latency. The later demo report describes
different trials and must not be combined with it as if it were the same run.
`examples/demo_results.py` and the existing local `scripts/plot_dev10.py` require
ignored local run directories; they are not the portable reproduction path.
An executed companion notebook is available at
[`notebooks/report_analysis.ipynb`](../notebooks/report_analysis.ipynb), including
the same metrics and failure counts. Its code uses only the standard library and
the local analyzer. Open it in a Jupyter-capable editor using the project Python
kernel, or use the CLI above without installing a notebook interface.

## Reproduce a live experiment

1. Start Docker, run `docker version`, and build with
   `docker build -t genai-sandbox:py311-v1 .`.
2. Fetch pinned assets with `python3 scripts/fetch_dabstep.py`, then run
   `python3 scripts/fetch_dabstep.py --verify-only`.
3. Check shared inputs without model calls:
   `uv run python -m examples.run_dabstep --architecture all --prepare-only`.
4. Configure ADC and verify the model/project access. Freeze the intended
   configuration and task set before inference. Current generation settings are
   empty (provider defaults) and `settings_frozen` is false, so do not describe
   this configuration as a fully frozen, deterministic experiment.
5. Start a new trial with `uv run python -m examples.run_dabstep --architecture all`.
   The default selection has three tasks. For the ten public development tasks,
   add `--task-id 5 49 70 1273 1305 1464 1681 1753 1871 2697`.
   A1 permits one model call/task; A2/A3 permit six each: at most 130 calls for
   the ten-task, three-architecture comparison. These calls are billable.
6. Preserve the printed output directory with its manifest, attempts, scores
   and summary. Resume only by supplying that directory with the same arguments
   and `--output-dir`. Changed inputs, code, settings or image invalidate resume.

Record the Git revision and dirty diff, interpreter version, lockfile, exact
model/settings, task IDs, dataset/scorer hashes, image ID, memory snapshot and
condition, and every attempt. Runners already capture extensive manifests;
archive the environment and raw outputs alongside them for submission. Failed
attempts remain in the denominator. Do not rerun failures and select successes.
Keep historical reports unchanged when controller behavior changes.

Exact model-output reproduction is not guaranteed by a manifest or seed. Use
matched tasks/settings, fresh trials, and report uncertainty; these small public
development sets informed implementation and are not held-out evidence.
Cost remains unknown unless a dated, applicable pricing model is verified.

## Validation layers

```sh
# All offline unit and mocked integration checks:
uv run --locked python -m unittest discover -s tests -v
# Real Docker isolation/integration; prepare image and DABstep assets first:
GENAI_DOCKER_TESTS=1 uv run --locked python -m unittest discover -s tests -v
```

The second command makes no model calls. Run it without other concurrent
`genai.sandbox=true` containers. It covers read-only mounts, non-root execution,
network isolation, timeouts, cleanup, resource/output bounds and native context.
Mocked runner integration covers dispatch, real controller execution, scoring,
artifact persistence, no-call resume, and manifest/category mismatch rejection.

## Performance

Existing controls bound model calls, executions, stdout/stderr and memory
retrieval bytes. Image IDs are resolved once per sandbox instance. CSV metadata
streams rows and retains only five samples. Text type inference now stops numeric
conversion attempts once a column is known to contain text, preserving the
existing text-dominates-number semantics. Tests cover mixed types, raw samples,
blank lines, malformed widths and empty input. This reduces preprocessing work;
it does not claim a measured improvement in model accuracy or API latency.
Use report call/token/latency totals to assess architecture cost tradeoffs.

Local microbenchmark on December 13, 2026: for 100,000 identical three-text-column
rows, the minimum of five single runs fell from 0.399 s to 0.058 s (about 6.9×).
The pre-change and current JSON outputs matched exactly. This is a synthetic
text-heavy case, not an end-to-end benchmark; numeric-heavy inputs and different
hardware can behave differently. Fixture: header `a,b,c`, followed by
`merchant,card,payment` repeated 100,000 times; time `csv_metadata(path)` with
`timeit.repeat(number=1, repeat=5)` against the pre-change Git version.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Import fails or SDK tests skip | Run `uv sync --locked` and use `uv run --locked python`, from the repository root. |
| Docker daemon unavailable | Start Docker Desktop or the Docker service and verify `docker version` shows a server. |
| Sandbox image missing | Build the image using the command above; execution never pulls or substitutes images. |
| Missing DABstep context | Run the asset fetcher, then `--verify-only`. |
| Asset checksum mismatch | Preserve the changed file for investigation; restore the exact pinned asset. Do not bypass checksum validation. |
| ADC or permission error | Configure ADC outside the repository; check project and model access in `config.json`. |
| Manifest changed on resume | Use the original code/config/assets, or create a separately named new trial. Do not edit the manifest to bypass the check. |
| `invalid_answer` despite successful Python | Inspect the trace. A2+ DABstep requires one valid `DABSTEP_RESULT` envelope and a matching final answer. |
| Timeout/output truncation | Inspect recorded stderr and timeout/truncation flags. Simplify generated computation or change budgets only for a new documented condition. |
| Demo/chart files missing | Those commands need ignored raw artifacts. Use the committed report analyzer for offline review. |
| Analyzer rejects report | Supply a scored DABstep report with one row/task/architecture and consistent saved counts; never remove failures to make validation pass. |
