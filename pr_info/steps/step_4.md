# Step 4 — Review loop and handoff use the round label

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Step 3 (`ReviewConfig.round_label`) is already in place. Write the tests
> first, then the implementation. Run pylint, mypy and the fast unit tests
> (see CLAUDE.md); all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/review/handoff.py`
- `src/mcp_coder/workflows/review/core.py`
- New: `tests/workflows/review/test_core_commit_labels.py`
- Modified: `tests/workflows/review/test_handoff.py`,
  `tests/workflows/review/test_handoff_route.py`,
  `tests/workflows/review/test_after_steps_llm_rebase.py`,
  `tests/workflows/review/test_core.py`

## WHAT

`handoff.py`:

```python
def round_log_message(config: ReviewConfig, run_number: int, round_number: int) -> str:
    """Return the commit message of a round-log commit."""
    return f"{config.round_label(run_number, round_number)}: add review log"

def _flush_round_log(
    project_dir: Path,
    message: str,                 # now required, default removed
    *,
    only: Path | None = None,
    push: bool = True,
) -> None: ...

def _route_to_human(
    config, project_dir, *, issue_number, update_issue_labels,
    post_issue_comments, log_path,
    run_number: int,              # new, required
    round_number: int, start_time, category=None, reason=None, rebase=None,
) -> int: ...
```

`_route_to_human` flushes with
`_flush_round_log(project_dir, round_log_message(config, run_number, round_number), only=log_path)`.

## HOW (`core.py`)

- Import `round_log_message` from `.handoff`.
- `pending_log: tuple[Path, str] | None = None`.
- Top of loop (keep it ABOVE `sha_before`, keep its comment):
  `log, message = pending_log; _flush_round_log(project_dir, message, only=log, push=False)`.
- Every terminal whole-tree `_flush_round_log(project_dir)` (dismiss-gate
  failure, dismiss success, no-reviewer-session, apply exception,
  commit-failed, push-failed, terminal after-steps) becomes
  `_flush_round_log(project_dir, round_log_message(config, run_number, round_number))`.
- The `FORMAT_BEFORE_GATE_MESSAGE` flush is unchanged.
- Fix commit: `commit_changes(..., label=config.round_label(run_number, round_number))`.
- End of loop body:
  `pending_log = (write_round_log(...), round_log_message(config, run_number, round_number))`.
- Rounds cap, CI branch: `log, message = pending_log; _flush_round_log(project_dir, message, only=log)`.
- Rounds cap, handoff: `log_path=pending_log[0] if pending_log else None`.
- All three `_route_to_human` calls add `run_number=run_number`.
- Keep `core.py` under the 750-line limit (check with `check_file_size`);
  the builders already live outside `core.py`.

## ALGORITHM

```
for round r:
    if pending_log: flush(pending_log.message, only=pending_log.path, push=False)  # label of round r-1
    sha_before = HEAD
    ... fix commit with label round_label(run, r)
    pending_log = (write_round_log(...), round_log_message(config, run, r))
cap: flush pending message / _route_to_human(run_number, round=MAX)
```

## DATA

`pending_log: tuple[Path, str] | None` — round-log path and its commit message.

## Tests

Existing tests to update:
- `test_handoff.py`: every `handoff._flush_round_log(tmp_path, ...)` call gets
  an explicit message (e.g. `"msg"`); line ~182 asserts
  `commit_paths.assert_called_once_with("msg", [log_path], tmp_path)`.
- `test_handoff_route.py`: every `_route_to_human(...)` call gets
  `run_number=1`; the flush asserts at lines ~74
  (`test_route_flushes_comments_labels_returns_zero`) and ~329
  (`test_route_skips_comment_when_gated_off`) both run `REVIEW_PLAN` with
  `round_number=1` and become
  `routed.flush.assert_called_once_with(tmp_path, "Plan review round 1: add review log", only=log_path)`;
  line ~469 (`REVIEW_PLAN`, `round_number=1`) asserts
  `commit_paths.assert_called_once_with("Plan review round 1: add review log", [log_path], tmp_path)`;
  add one case with `run_number=2` → `"Code review 2 round <r>: add review log"`.
- `test_after_steps_llm_rebase.py`: the `_route_to_human` call gets `run_number=1`.
- `test_core.py` line ~173: `commit_changes` asserted with
  `label="Plan review round 1"` (or the lane that test runs) in addition to
  the existing kwargs.

New `tests/workflows/review/test_core_commit_labels.py` (use the `env`
fixture and `_run` from `conftest.py`):
- Fix commit of round 1 carries `label="Code review round 1"`.
- Round 1 tasks → round 2 dismiss: the scoped `commit_paths` call (landed at
  round 2's entry) has message `"Code review round 1: add review log"`; the
  terminal whole-tree flush is the last `commit_all_changes` call:
  `env.commit_all_changes.call_args_list[-1].args[0] == "Code review round 2: add review log"`.
  Do not use `assert_called_once_with`: the implementation lane's dismiss
  first commits `FORMAT_BEFORE_GATE_MESSAGE` through the same mock.
- With `pr_info/implementation_review_log_1.md` already present in `tmp_path`
  (run 2): fix label `"Code review 2 round 1"`.
- Escalate verdict in round 1 → `_route_to_human` flush message
  `"Code review round 1: add review log"`.
- Rounds cap (all rounds `tasks`): the last log flushes with
  `"Code review round 5: add review log"` (`REVIEW_MAX_ROUNDS`).
