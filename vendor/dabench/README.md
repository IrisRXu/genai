Pinned scoring primitives from InfiAgent/InfiAgent, revision
`3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c`.

`scoring.py` preserves `extract_format` and `is_equal` verbatim, with an added
import/attribution wrapper. The full original file is retained at
`upstream/eval_closed_form.py`; see `NOTICE` for its source hash and attribution,
and `LICENSE` for the original Apache-2.0 license.

The project adapter in `evaluation/evaluator.py` counts missing/empty predictions
as incorrect instead of dropping them, while keeping exact text or numeric
absolute-error-below-1e-6 comparison unchanged. No fuzzy matching or LLM judge.

Source: https://github.com/InfiAgent/InfiAgent/blob/3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c/examples/DA-Agent/eval_closed_form.py
