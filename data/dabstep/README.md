# DABstep dev integration

Pinned official repository: https://huggingface.co/datasets/adyen/DABstep

Dataset revision: `a365e7c44be7e9d7b9c12e2db50fae4e7adeb8ab`.
License: **CC BY 4.0**; original attribution/license in `upstream/LICENSE`.
All source bytes, derived transformations and SHA-256 hashes are recorded in
`manifest.json`. The dataset has no connection to the similarly numbered
InfiAgent-DABench tasks; DABstep IDs are strings and use native answer guidelines.

## Local files and labels

- `context/`: seven original read-only resources (CSV, JSON and Markdown), about
  24 MB total. Excluded from Git and fetched reproducibly with the script below.
- `tasks/dev.jsonl`: ten official dev questions with their guidelines and levels;
  the `answer` field is removed before any loader can render them.
- `labels/dev.jsonl`: matching reference answers, for evaluation only.
- `upstream/dev.jsonl`: verbatim original dev records, including gold answers;
  preserved for provenance, never mounted or included in prompts.
- `upstream/README.md` and `upstream/LICENSE`: original documentation/attribution.

Download missing assets after cloning, or verify existing files:

```sh
python scripts/fetch_dabstep.py
python scripts/fetch_dabstep.py --verify-only
```

Downloads are pinned to the recorded revision and checked before saving. Changed
local files fail verification instead of being overwritten. The script uses only
Python's standard library; no Hugging Face account, datasets package or token is
required for these public assets. Never pass `data/dabstep` as a sandbox mount.

## Common input policy

`evaluation/dabstep_dataset.py` renders the complete question/guidelines, the
full `manual.md` and `payments-readme.md`, deterministic CSV metadata and first
five raw rows, and JSON structure plus its first two records. No derived answers,
solutions or relevant-rule hints are supplied. All seven context files are
individually mounted as `/data/<basename>` under an explicit allowlist.

The same task packet is available to A1 and A2. A1 retains its one-call/one-
execution limit. A2 retains the existing six-call/five-execution controller but
uses DABstep native final answers. Runtime isolation, image, libraries and limits
are shared. Files/variables do not survive between executions.

`experiments/dabstep_dev.json` selects hard IDs **1305, 1753, 1871** before model
execution. The user narrowed this first run to **A1 only**: at most three model
calls and three executions. Other dev IDs and optional A2 support are available
explicitly; there is no automatic architecture comparison.

## Native scoring

The unmodified official scorer is pinned separately in `vendor/dabstep/`.
`evaluation/dabstep_evaluator.py` scores all attempts, including failures.
Native answers may be numbers, strings, comma-separated lists or an empty string
when requested. They are not wrapped in DABench `@name[value]` fields. Scoring
occurs only after predictions have been saved; no label feedback goes to agents.

Known upstream weakness: numeric extraction omits a leading minus sign. The
adapter preserves official results but separately records numeric sign and
absolute error, so a sign error cannot be mistaken for a verified computation.
The dev set has public answers and this is a small exploratory run, not evidence
of held-out benchmark performance or statistical significance.

## Full dev completion

All ten dev tasks have now been attempted by A1 once each. The remaining seven
were run separately, then merged with the unchanged original three attempts.
Combined output and process artifacts: `results/dabstep/a1-dev10-20261207/`.
Official result: 3/10, with correct IDs 5, 1305 and 1464; easy 1/3, hard 2/7.
No A2 inference or task retries were used. See
`reports/dabstep_a1_dev10_20261207.json` and the combined directory's source
manifests for full provenance. The original three-task experiment is retained.
