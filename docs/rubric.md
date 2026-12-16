# Rubric coverage review

> Historical review. See the [current tutorial](tutorial.md) and [final results](../reports/inputs/README.md) for updated coverage and reproduction instructions.

Reviewed December 13, 2026. The rubric totals **30 points**. This is an evidence
map, not a guarantee of the instructor's score. The code and offline workflow
cover most criteria; the qualifications below remain material to submission.

| Criterion | Points | Evidence and assessment |
| --- | ---: | --- |
| Clean and organized code structure | 2 | Shared contracts in `core/`, controllers in `agents/`, adapters in `evaluation/`, runnable workflows in `examples/`. README maps responsibilities and identifies two historical placeholder modules. |
| Comprehensive documentation | 2 | README quick start, `design.md`, `spec.md`, reproduction guide and this evidence map. Older chronological sections are historical, not current acceptance evidence. |
| Unit tests and error handling | 2 | Tests cover parsing, provider failures, execution failures, timeouts, budgets, memory and verification. New metadata/report edge cases are included. |
| Code optimization | 2 | Streaming CSV metadata with five retained samples; redundant conversions stop once a column is text. Linear report aggregation and bounded retrieval. |
| Successful implementation of proposed features | 2 | A1/A2/A3 controllers, dataset/scorer adapters, bounded sandbox, manifests and resumable runners exist. A4/A5 and memory extend the proposal. Full original pilot acceptance is not established solely by these tests. |
| Robust error handling | 2 | Failure statuses and traces, no hidden model retry, bounded timeout/cleanup, input allowlists and manifest mismatch rejection. Analyzer rejects malformed/duplicate/incomplete results. |
| Performance optimization | 2 | Bounded calls/output/retrieval, cached immutable image resolution, streaming preprocessing; synthetic CSV timing is documented. End-to-end speedup is not claimed. |
| Integration testing | 2 | Hard10 and memory-runner integration exercise dispatch, persistence, scoring and resume with mocked services. Eight real Docker checks exist but could not run during this review because Docker was stopped. |
| Reproducible experiments | 2 | Locked dependencies, pinned data/scorer/image, selections and per-run manifests; committed first-A1 report reproduces offline. Full raw traces of later comparisons remain ignored/local, and provider output is nondeterministic. |
| Well-documented experimental setup | 2 | `docs/reproduction.md` specifies environment, credentials, input verification, conditions, budgets, resume and provenance. Shared generation defaults remain unfrozen in `config.json`. |
| Clear presentation of results | 2 | Committed per-task JSON with failure analysis; `reports/DABstep-demo-results.md` has comparative tables. First A1 report and later demo trials are explicitly distinguished. |
| Analysis scripts and notebooks | 1 | Portable `scripts/analyze_report.py` and executed `notebooks/report_analysis.ipynb`; original demo/merge scripts remain available. |
| Clear installation instructions | 2 | README locked-environment quick start and Docker build instructions. |
| Environment setup guide | 2 | Host versus sandbox dependencies, Python version, ADC and model configuration described in reproduction guide. |
| Usage examples and demonstrations | 2 | Offline analyzer/notebook, input-only preparation, live A1–A5 runners, demo guide and saved reports. |
| Troubleshooting guide | 1 | Reproduction guide covers dependency, Docker, asset, ADC, resume, answer-format and analysis failures. |

## Validation performed

- Existing project environment: **137 tests discovered, 129 passed, 8 skipped**.
  All skips are opt-in real Docker checks. No model calls were made.
- Clean-checkout simulation (tracked files plus new analysis/tests, excluding
  ignored datasets and local runs): **137 discovered, 126 passed, 11 skipped**.
  The additional skips need downloaded context or local run artifacts.
- The committed report CLI reproduces 3/10 accuracy and 88,584 tokens.
- All three notebook code cells executed successfully using project Python.
- CSV optimization output matched the previous implementation on a 100,000-row
  synthetic fixture; timing and limitations are in the reproduction guide.
- GitHub Actions configuration now runs offline tests on Python 3.11 and 3.12
  and reproduces the saved summary. Hosted CI has not been run from this review.

## Remaining submission limitations

1. Start Docker, prepare pinned assets/image and run the documented integration
   command to obtain fresh isolation evidence.
2. Archive the manifests and raw attempts behind every comparative result you
   submit. The portable analyzer proves saved-report consistency, not missing
   trace provenance. Existing local chart files are not required by this path.
3. Freeze explicit generation settings for any new experiment, and distinguish
   public development trials from the original proposed 12–15-question pilot.
   `spec.md` contains historical unchecked criteria; do not claim all are met.
4. Cost estimates in historical demo material are historical estimates; this
   review did not verify current prices or billable usage. Unknown cost remains
   unknown in new analysis.

No paid experiments, score changes, or replacement of historical attempts were
needed for these additions. Existing untracked chart assets and plotting code
were left untouched.
