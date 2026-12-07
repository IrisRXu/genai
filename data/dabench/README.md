# DABench local subset

Contains **only question ID 0**, selected for initial A1/A2/A3 development:
calculate the mean passenger fare from `test_ave.csv`, rounded to two decimals.
Question fields and CSV values are unchanged from upstream.

| File | Purpose |
| --- | --- |
| `da-dev-questions.jsonl` | One original question record: ID 0, easy, including constraints and output format. |
| `da-dev-tables/test_ave.csv` | Original CSV associated with question 0. |
| `da-dev-labels.jsonl` | One original label record, for evaluation only. |
| `manifest.json` | Source revision, selection reason, transformations and SHA-256 hashes. |
| `upstream/README.md` | Original upstream README, including attribution and license declarations. |

All architectures must receive the same question, constraints, format, CSV
metadata and sample. The shared task renderer should refer to
`/data/test_ave.csv` inside the sandbox. Mount **only the selected CSV** read-only;
never mount this whole directory or include labels/expected answers in prompts.

This is a one-question subset, not the complete benchmark. The shared
`experiments/pilot.json` remains unchanged and unfrozen. Do not reuse a development
question as a held-out pilot question without explicitly revising the plan.

Source: [InfiAgent/InfiAgent](https://github.com/InfiAgent/InfiAgent), revision
`3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c`.
[Original benchmark directory](https://github.com/InfiAgent/InfiAgent/tree/3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c/examples/DA-Agent/data).
Upstream declares **CC BY-NC 4.0 for data** and **Apache-2.0 for code**;
see the preserved [upstream README](upstream/README.md) and the
[CC BY-NC 4.0 license](https://creativecommons.org/licenses/by-nc/4.0/).
No upstream agent or scoring code is imported with this subset.
