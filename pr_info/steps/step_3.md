# Step 3 — Retry once when main moved

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Steps 1–2 are done. Write the tests first, then the code. Two explicit rounds, no loop. One
commit.

## WHERE

- `src/mcp_coder/workflows/fix_conflict/steps.py`
- `src/mcp_coder/workflows/fix_conflict/core.py`

## WHAT

- `steps.py`:
  - `merge_verdict(run, branch, outcome, retry: bool = False) -> tuple[str | None, str | None]`:
    with `retry=True`, a `dirty` state does not call `phase.fail()` (a second round follows).
    Docstring: the phase ends with `error` when a verdict remains and no retry follows.
  - `log_second_round(run: RunContext) -> None`: logs at OUTPUT
    `"PR still conflicting after the push; the base branch moved during the run - starting a second rebase round"`.
- `core.py` `fix_conflict`: after round 1, if `outcome.ok and state == "dirty"`: log, rebase
  again, judge again with `retry=False`. Everything after the verdict is unchanged and uses the
  last round's outcome. Update the docstrings of `fix_conflict` and `run_fix_conflict_workflow`.

## HOW

`core.py` imports `log_second_round` from `.steps`.

## ALGORITHM (core.fix_conflict)

```
outcome = rebase_onto_base(run)
state, verdict = merge_verdict(run, branch, outcome, retry=outcome.ok)
if outcome.ok and state == "dirty":
    log_second_round(run)
    outcome = rebase_onto_base(run)
    state, verdict = merge_verdict(run, branch, outcome)
if verdict: raise verdict_abort(verdict, outcome, branch)   # rest unchanged
```

## DATA

Unchanged return types.

## TESTS

- `tests/workflows/fix_conflict/test_core.py` (the `_patched` helper gets a list of outcomes as
  `side_effect` for `rebase_with_llm_fallback` where needed):
  - ok + `dirty`, then ok + `clean` → rebase called twice, `pr_created` label, exit 0, the
    second-round line logged once;
  - ok + `dirty` twice → status-74, rebase called exactly twice (no third round);
  - ok + `clean` → rebase called once, no second-round line;
  - not-ok outcome + `dirty` (e.g. `conflict`) → no second round (existing cases keep passing);
  - with `auto_merge`, a successful retry hands over to auto-merge once.
- `tests/workflows/fix_conflict/test_phase_lines.py`:
  - `test_dirty_state_logs_merge_verdict_error` (ok outcome, always `dirty`) now sees two
    `merge_verdict` pairs: first `ok`, second `error`;
  - new: `dirty` then `clean` → both `merge_verdict` pairs `ok`, no phase with `status=error`.
- `tests/workflows/fix_conflict/test_steps.py`:
  - `test_merge_verdict_phase`: new case `merge_verdict(_run(), BRANCH, _OK, retry=True)` with
    `dirty` → returns `("dirty", "still conflicting")` and the phase ends `ok`;
  - new: `log_second_round` logs the second-round line once at OUTPUT.
- Integration tests: none.
