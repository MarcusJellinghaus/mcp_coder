# Step 1 — Move the pure scheduling rules out of `sources/pr_health.py`

Pure refactor, no behaviour change. `sources/pr_health.py` is at 731 of 750
lines; later steps add about 30 lines. See `pr_info/steps/summary.md`
("File size").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement only this step: move `is_final`, `_next_due` and the constants
> they use from `src/mcp_coder/hub/core/sources/pr_health.py` into a new
> module `src/mcp_coder/hub/core/sources/pr_health_rules.py` with
> `move_symbol`, so every caller imports them from `pr_health_rules`. No
> re-exports: `pr_health.py` imports only the names it uses itself and its
> `__all__` drops the moved names. No behaviour change. Run the project's
> checks for the changed modules and commit once.

## WHERE

- New: `src/mcp_coder/hub/core/sources/pr_health_rules.py`
- New: `tests/hub/core/sources/test_pr_health_rules.py` (the `is_final`
  tests, moved from `test_pr_health.py`)
- Changed: `src/mcp_coder/hub/core/sources/pr_health.py`
- Changed (imports only): `tests/hub/core/sources/test_pr_health.py`,
  `tests/hub/core/sources/test_pr_health_open_prs.py`,
  `tests/hub/core/sources/test_pr_health_unknown_recheck.py`

## WHAT

Move unchanged (code and docstrings):

- constants `RECHECK`, `GRACE`, `UNKNOWN_RECHECK`, `UNKNOWN_RETRIES`
- `def is_final(health: PrHealth) -> bool`
- `def _next_due(health: PrHealth, now: datetime, streak: int) -> tuple[datetime | None, int]`,
  renamed `next_due_at` (see HOW)

`pr_health_rules.py` gets a one-line module docstring
("Pure scheduling rules of the ``pr_health`` source: finality and next due time.")
and imports only `datetime`, `timedelta` and `PrHealth`.

## HOW

- Use `move_symbol` (source `pr_health.py`, dest `pr_health_rules.py`) for
  all six names in one call, so the tool rewrites every import. Callers
  today are only the tests listed under WHERE; they import the moved names
  from `mcp_coder.hub.core.sources.pr_health_rules` afterwards.
- Rename `_next_due` → `next_due_at` (allowed edit: private → public, it is
  now imported across modules; `next_due_at` avoids shadowing the local
  `next_due` variables in `pr_health.py`). Use `rename_symbol`.
- `pr_health.py` imports from `.pr_health_rules` only what it uses itself:
  `GRACE`, `RECHECK`, `UNKNOWN_RETRIES`, `next_due_at`. No re-exports:
  remove `GRACE`, `RECHECK`, `UNKNOWN_RECHECK`, `UNKNOWN_RETRIES` and
  `is_final` from `pr_health.__all__`. `pr_health_rules.py` gets an
  `__all__` with the five public names plus `next_due_at`.
- The `pr_health` module docstring keeps naming `RECHECK` /
  `UNKNOWN_RECHECK` / `UNKNOWN_RETRIES` (they still describe the source's
  behaviour); no other docstring edits.
- `pr_health_rules.py` must not import `pr_health` (no cycle).
- Move the `is_final` tests of `test_pr_health.py` to the new
  `tests/hub/core/sources/test_pr_health_rules.py` (tests mirror source);
  update the `test_pr_health.py` module docstring (drop "and ``is_final``").

## ALGORITHM

None (move only).

## DATA

Unchanged.

## Tests

No new tests. The existing `tests/hub/core/sources/test_pr_health*.py`
tests must pass unchanged apart from import paths and the moved `is_final`
tests. Verify the pure move:

- same total test count before and after (the moved `is_final` tests run
  from `test_pr_health_rules.py`);
- no import of a moved name from `pr_health` remains
  (`search_files` for `pr_health import` with `RECHECK|GRACE|UNKNOWN_|is_final`);
- mypy, ruff, pytest for the changed modules; `check_file_size` shows
  `pr_health.py` well under the limit.
