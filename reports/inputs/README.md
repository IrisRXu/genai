# Evidence for the final comparisons

Run `python3 -m scripts.reproduce --tables-only` from the repository root.
The script reads these three inputs and the committed DABstep files. It never
loads a model client or a local run directory.

- **dev_predictions.jsonl** contains 90 rows exported from the comparison
  runs' score records. Each row keeps the task ID, answer, status, calls,
  elapsed seconds and provider token counts. Correctness is recomputed with
  the [pinned scorer](../../vendor/dabstep/provenance.json) and the [public
  labels](../../data/dabstep/labels/dev.jsonl). Failed attempts remain in the
  denominator. The official numeric parser can overlook a minus sign. Times
  are summed before rounding. A3 now uses its exact 747,387 tokens and all
  ten recorded outcomes instead of the rounded slide estimate.
- **leaderboard.csv** transcribes reported Easy and Hard percentages from
  the team's [DABstep submissions](https://huggingface.co/spaces/adyen/DABstep)
  under irisxu. The [frozen selection](../../experiments/dabstep_full450.json)
  provides 72 Easy and 378 Hard questions. For each split, the script requires
  exactly one integer count compatible with the rounded percentage. It sums
  the counts before dividing by 450. This reproduces the reported table.
  Offline verification of hidden labels or paired per-question errors is
  unavailable without scorer records.
- **a6_usage.json** preserves the full run's aggregate status counts, token
  usage and submission hash. Accuracy is null in this file because scoring
  was external. The cost estimate uses USD 0.30 per million input tokens
  and USD 2.50 per million output tokens including reported thinking tokens.
  This excludes engineering time, infrastructure and tool maintenance.

## Local run provenance

| Condition | Original folder under `result/dabstep/` |
|---|---|
| A1 | dev10-a1-a2-a3 (A1 rows only) |
| A2, A3, A4 | dev10-evidence-v3-A2, dev10-evidence-v3-A3, dev10-evidence-v3-A4 |
| A2, A4, A5 with memory | demo-A2-memory, demo-A4-memory, demo-A5-memory |
| A6 with predicates | demo-A6-memory-v3 |
| A6 with domain tools | demo-A6-memory-tools-v1 |
| Full A6 usage | full-A6-memory-tools-v1/summary.json |

The separate A1 trial in `reports/dabstep_a1_dev10_20261207.json` predates
this comparison. Raw prompts, execution traces, local credentials and Docker
images are unnecessary for the offline analysis. See [A6 examples](../DABstep-A6-smoke.md)
for how two scripts can agree on the wrong metric. Development questions informed
tool design, so development performance should be treated as exploratory.
