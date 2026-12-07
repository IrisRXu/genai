# DABench local subset

Contains **23 development questions**: the original easy/medium/hard examples and
two disjoint batches of 10 additional official hard tasks. Question fields and
CSV values are unchanged from upstream. Selections were fixed before model
execution in `experiments/hard10.json` and `experiments/hard2.json`; failed cases
were not replaced or retried.

| ID | Upstream level | CSV | Task |
| --- | --- | --- | --- |
| 0 | easy | `test_ave.csv` | Mean passenger fare, rounded to two decimals. |
| 5 | medium | `test_ave.csv` | Create `FamilySize = SibSp + Parch`, then calculate its Pearson correlation with `Fare`; do not apply extra cleaning. |
| 724 | hard | `auto-mpg.csv` | Remove acceleration values with Z-scores outside [-3, 3], then calculate the remaining mean and population standard deviation. |
| 77 | hard | `microsoft.csv` | Find the month/year with the highest monthly mean closing price. |
| 178 | hard | `titanic.csv` | Impute embarkation, encode sex and min-max scale fares. |
| 309 | hard | `titanic.csv` | SciPy skewness/kurtosis and within-one-standard-deviation counts. |
| 415 | hard | `titanic_train.csv` | Fare statistics and t-test for male survivors versus nonsurvivors. |
| 496 | hard | `percent-bachelors-degrees-women-usa.csv` | STEM feature mean/range for years 2000 onward. |
| 572 | hard | `tr_eikon_eod_data.csv` | SPX maximum date and previous-row AAPL percentage change. |
| 574 | hard | `tr_eikon_eod_data.csv` | Missing-value handling, scaling and three stock correlations. |
| 662 | hard | `YAHOO-BTC_USD_D.csv` | Median and sample standard deviation of daily price changes. |
| 665 | hard | `YAHOO-BTC_USD_D.csv` | Mean imputation and quartile-based price categories. |
| 733 | hard | `gapminder_cleaned.csv` | Log10 GDP-per-capita feature statistics. |
| 109 | hard | `test_Y3wMUE5_7gLdaTN.csv` | Loan amounts by education and t-test. |
| 142 | hard | `election2016.csv` | Vote differences, correlation and significance. |
| 282 | hard | `veracruz 2016.csv` | Agri/Residential correlation and upper-tail outliers. |
| 326 | hard | `0020200722.csv` | Event-hour feature and event-type correlation. |
| 419 | hard | `bitconnect_price.csv` | Weekday/weekend opening prices and t-test. |
| 452 | hard | `baro_2015.csv` | Wind-direction filter and wind/pressure correlation. |
| 529 | hard | `titanic_test.csv` | SibSp/Parch correlation and significance. |
| 530 | hard | `titanic_test.csv` | Sex-specific age/fare correlations. |
| 669 | hard | `my_test_01.csv` | Income IQR outlier removal and cleaned statistics. |
| 690 | hard | `ravenna_250715.csv` | Wind-speed outlier removal and cleaned statistics. |

| File | Purpose |
| --- | --- |
| `da-dev-questions.jsonl` | Twenty-three original records, including constraints and output formats. |
| `da-dev-tables/test_ave.csv` | Original CSV for questions 0 and 5 (715 rows). |
| `da-dev-tables/auto-mpg.csv` | Original CSV for question 724 (392 rows). |
| Other `da-dev-tables/*.csv` | Sixteen additional, byte-for-byte original CSVs for both hard batches. |
| `da-dev-labels.jsonl` | Twenty-three original label records, for evaluation only. |
| `manifest.json` | Source revision, selection reason, transformations and SHA-256 hashes. |
| `upstream/README.md` | Original upstream README, including attribution and license declarations. |

All architectures must receive the same question, constraints, format, CSV
metadata and sample. The shared task renderer should refer to
`/data/<file_name>` inside the sandbox. Mount **only the selected CSV** read-only;
never mount this whole directory or include labels/expected answers in prompts.

For ID 5, `FamilySize` is exactly `SibSp + Parch`, without adding the passenger.
For ID 724, calculate the initial Z-scores with population standard deviation,
filter once (two outliers), and calculate the final population standard deviation
(`ddof=0`). All requested results use two decimal places. Independent calculations
matched all official label values for these original cases. The user subsequently
ran A1 on IDs 5 and 724 successfully; the hard-10 batch is documented separately.

This is a development subset, not the complete benchmark. The shared
`experiments/pilot.json` remains unchanged and unfrozen. Do not reuse a development
question as a held-out pilot question without explicitly revising the plan.

From the project root, with Docker Desktop running and the sandbox image built,
run handwritten sandbox examples (no model call, no label loading):

```sh
python -m examples.check_sandbox --question-id 5
python -m examples.check_sandbox --question-id 724
```

These examples validate calculations and sandbox execution, not agent accuracy.

## Hard-10 first-trial results

All ten additional hard tasks received exactly one A1 model request and one
Docker execution. Strict official scoring gives **7/10** correct, retaining
all failures. Unsuccessful IDs are 178 (decimal formatting inside a composite
string), 572 (upstream format/label inconsistency) and 662 (runtime failure from
unhandled missing prices). The remaining seven passed all labeled components.

For ID 572, the question requires `YYYY-MM`, while the unchanged official label
is `2018-01-26`. The model followed the requested format and produced `2018-01`;
strict failure is preserved, but this is not evidence of a wrong date calculation.
Do not silently change the question, gold label or scoring rule based on results.

See `reports/baseline_hard10_20261207.json` for the shareable result summary and
failure analysis. Raw run manifests, traces and reports remain under ignored
`results/hard10/a1-hard10-20261207/`. These are single-trial development results.

## Second hard batch

The second batch's full artifacts are in the explicitly requested directory
`result/hard2/` (singular `result`). The primary pipeline score is **9/10**.
All ten executions succeeded; ID 529 alone was marked `invalid_answer` because
our controller rejects a trailing period. Its three values all match labels,
and the question's format itself includes that period. Diagnostic official
parsing of the original stdout gives 10/10 matches, recorded separately from
the unchanged primary result. No model calls were repeated and the validator
was not changed after observing this result. See `failure_analysis.json` there.

Source: [InfiAgent/InfiAgent](https://github.com/InfiAgent/InfiAgent), revision
`3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c`.
[Original benchmark directory](https://github.com/InfiAgent/InfiAgent/tree/3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c/examples/DA-Agent/data).
Upstream declares **CC BY-NC 4.0 for data** and **Apache-2.0 for code**;
see the preserved [upstream README](upstream/README.md) and the
[CC BY-NC 4.0 license](https://creativecommons.org/licenses/by-nc/4.0/).
No upstream agent or scoring code is imported with this subset.
