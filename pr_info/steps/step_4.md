# Step 4 — Move `scrub_text` to `hub/core/redaction.py` (pure move)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 4** as described in
`pr_info/steps/step_4.md`. Steps 1–3 are done. This is a pure move: follow
`.claude/knowledge_base/refactoring_principles.md`. Only touch the files listed under
WHERE. One commit for this step.

## WHERE

- `src/mcp_coder/hub/core/redaction.py` (new)
- `src/mcp_coder/hub/core/diagnostics.py`
- `tests/hub/core/test_redaction.py` (new)
- `tests/hub/core/test_diagnostics.py`

## WHAT

`hub/core/redaction.py` — receives `_KEYS`, `_TOKEN_RE`, `_PAIR_RE` and `scrub_text`
from `diagnostics.py`, unchanged. Module docstring: Qt-free redaction usable from all
of `hub/core` (nothing in `hub/core` may import `diagnostics`).

`tests/hub/core/test_redaction.py` — receives the five `scrub_text` tests from
`tests/hub/core/test_diagnostics.py:171-208`: `test_scrub_github_tokens`,
`test_scrub_bearer`, `test_scrub_pairs_keep_key`, `test_scrub_pair_with_bearer_value`,
`test_scrub_keeps_sha`.

## HOW

- Source: `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/hub/core/diagnostics.py",
  symbol_names=["_KEYS", "_TOKEN_RE", "_PAIR_RE", "scrub_text"],
  dest_file="src/mcp_coder/hub/core/redaction.py")`.
- Tests: `move_symbol` the five tests from `tests/hub/core/test_diagnostics.py` to
  `tests/hub/core/test_redaction.py`. `SHA` is also used by other tests in
  `test_diagnostics.py`: keep it there and define the same constant in
  `test_redaction.py` (or import it), whichever the tool produces with the smaller
  hand edit.
- `diagnostics.py`: remove `"scrub_text"` from `__all__`. Keep only its own
  `from .redaction import scrub_text`, which `clean` uses. No re-export: nothing
  outside `diagnostics.py` imports `scrub_text` from there afterwards.
- `test_diagnostics.py`: drop `scrub_text` from its `diagnostics` import; update the
  module docstring if it still names redaction tests.
- Remove the `re` / `SENSITIVE_KEY_PATTERNS` imports from `diagnostics.py` only if
  they become unused.

## DATA

No behaviour change.

## Verify

- Same test count as before the step; the five tests run from `test_redaction.py`.
- `run_lint_imports_check` passes (`redaction.py` imports only `mcp_coder.utils`).
