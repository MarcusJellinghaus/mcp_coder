# Step 6 — review workflow phases (review-implementation and review-plan)

## LLM prompt

> Read `pr_info/steps/summary.md` (per-workflow phases, status rules) and
> implement `pr_info/steps/step_6.md`. Tests first, then the wraps. Use the MCP
> tools only. Run mypy, ruff, the targeted pytest for `tests/workflows/review/`
> (unit filter from CLAUDE.md), `check_file_size` and the formatter. This step
> is one commit.

## Precondition

`src/mcp_coder/workflows/review/core.py` must be ≤ 750 lines after this step
(it is 719 before; the plan adds about 18). If `check_file_size` reports it
above 750 after formatting, extract the review round body into a new module
`src/mcp_coder/workflows/review/round.py` (a function taking the round's
inputs and returning the round's result, with the `with log_phase(...)` block
and its `phase.fail()` calls inside it), as the issue's 750-line constraint
names. Do not add an allowlist entry. Tests that patch names on `core` must
then patch them where `round.py` looks them up.

## WHERE

- `src/mcp_coder/workflows/review/core.py`
- `src/mcp_coder/workflows/review/steps.py`
- `src/mcp_coder/workflows/review/gates.py`
- `src/mcp_coder/workflows/review/handoff.py`
- New: `tests/workflows/review/test_phase_lines.py`

## WHAT / HOW

Decorators:

```python
# steps.py
@log_phase("context")
def _resolve_context(config, project_dir) -> tuple[int | None, str | None]: ...
# gates.py
@log_phase("ci_proven_gate")
def check_ci_proven_gate(project_dir) -> tuple[str | None, str | None]: ...
# handoff.py
@log_phase("round_log_flush")
def _flush_round_log(...): ...
```

Flag-gated `with` (review-plan gets no line because it returns first):

```python
# steps.py::_after_steps
if not config.run_after_steps:
    return None, None, None
with log_phase("after_steps"):
    ...  # rest of the body re-indented, unchanged

# gates.py::check_open_tasks_gate
if not config.enforce_implementation_gates:
    return None, None
with log_phase("open_tasks_gate"):
    ...  # rest of the body re-indented, unchanged
```

`core.py`:

```python
for round_number in range(1, REVIEW_MAX_ROUNDS + 1):
    with log_phase("review_round", step=round_number) as phase:
        ...  # existing round body, re-indented
```

- Before each of the 10 `return _fail(` statements **inside the round body**,
  add `phase.fail()`. The two `_fail` calls before the loop (formatter
  pre-flight, open-tasks gate) and the one after the loop (rounds cap with an
  open CI finding) are outside any round — unchanged.
- At the dismiss success path, before `return rc`: `if rc != 0: phase.fail()`.
- `_route_to_human` returns are handoffs, not failures — no `fail()`.
- `branch_status` around the PR-feedback fetch:
  ```python
  with log_phase("branch_status"):
      status = collect_branch_status(project_dir)
  ```

Keep all names that tests patch on `core` (`collect_branch_status`,
`commit_changes`, `push_changes`, `run_formatters`, `get_latest_commit_sha`,
`round_applied`, `_fail`, `next_run_number`, `time`) as module globals of
`core.py`.

## ALGORITHM

```
for each round n: open phase review_round step=n
  [branch_status phase around collect_branch_status]
  existing round logic; before each failing `return _fail(...)`: phase.fail()
  dismiss path: if label rc != 0: phase.fail()
end of with → end line (also on return / exception)
```

## DATA

Exit codes and round-log behaviour unchanged.

## Tests (`tests/workflows/review/test_phase_lines.py`) — write first

Use `phase_lines` and the `env` fixture / `_run` helper of
`tests/workflows/review/conftest.py` (note: `env` patches `core.commit_changes`
etc., so no shared `commit`/`push` lines there — do not assert them).

1. Implementation lane, round 1 `dismiss` → `context` once and
   `open_tasks_gate` once (both before the round loop, so not nested),
   `review_round step=1` `ok`, and `branch_status` once, `after_steps` once,
   `ci_proven_gate` once, `round_log_flush` ≥ 1 — these four inside the round
   by line order.
2. Implementation lane, round 1 `tasks`, round 2 `dismiss` → `review_round`
   pairs with `step=1` and `step=2`.
3. A failing round (e.g. unparseable verdict after repairs, or the CI-proven
   gate failing) → that `review_round` end has `status=error`.
4. Plan lane (`REVIEW_PLAN`) dismiss → `context` and `review_round` lines, but
   no `open_tasks_gate`, `after_steps`, `branch_status` or `ci_proven_gate`.
5. `check_open_tasks_gate` / `_after_steps` called directly with the plan
   config → no phase lines.

## Checks

mypy, ruff, pytest `tests/workflows/review/` (unit filter), `check_file_size`
(`core.py` ≤ 750), formatter.
