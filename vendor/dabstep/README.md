# Pinned DABstep scorer

Source: https://huggingface.co/spaces/adyen/DABstep

Revision: `d4431c2e4a695cbe43c33aab2adaa304a37ae64a`.

`scorer.py` is the **unmodified**, byte-for-byte original file
`dabstep_benchmark/evaluation/scorer.py`. `provenance.json` records its hash.
The source repository declares **CC BY 4.0**; see the preserved `LICENSE`,
`NOTICE`, and `UPSTREAM_README.md`. This differs from the Apache-2.0 license
declared by the separate InfiAgent-DABench code.

The project adapter is `evaluation/dabstep_evaluator.py`. It keeps every selected
task in the denominator and never treats an execution failure as a legitimate
empty-string answer. It does not change official numerical/string/list matching.

The upstream numeric regex does not preserve minus signs. This is documented
and regression-tested as an upstream scoring weakness; official scores are
retained and separate numerical diagnostics expose sign/error discrepancies.
