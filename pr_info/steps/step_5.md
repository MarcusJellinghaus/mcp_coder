# Step 5 — Wire the loop into the engine; request-scoped fix prompt

See [summary.md](./summary.md): all of "Architectural / design changes".

## WHERE

- `src/mcp_coder/workflow_steps/rebase/engine.py`
- `src/mcp_coder/workflow_steps/rebase/prompt.py`
- `src/mcp_coder/workflow_steps/rebase/checks.py` — remove `_run_all_checks`
  and `FixTexts`; update the module docstring.
- `src/mcp_coder/workflow_steps/rebase/git_only.py` — `LlmRebaseStats`
  docstring.
- Tests: `tests/rebase_fixtures.py`, `tests/workflow_steps/rebase/`
  (`test_engine.py`, `test_engine_regression.py`, `test_engine_safety_net.py`,
  `test_engine_branch_moved.py`, `test_fallback.py`, `test_prompt.py`,
  `test_checks.py`, `test_command_toolkit_binding.py`),
  `tests/workflows/fix_conflict/test_output_lines.py`, plus any other test
  that patches `_run_all_checks` or uses `patched.all_checks`.

## WHAT

`engine.py`:

- Delete `_baseline`, `_run_checks`, `_fix_regressions` and
  `_MAX_FIX_ATTEMPTS`; drop the baseline call before the `try`.
- `_Run` gains `fix_turns: int = 0`.
- New `_verify(run: _Run) -> tuple[int, RebaseOutcome | None]`.
- New `_fix_turn(run: _Run, request: str, regression_text: str, fix_text: str) -> None`.
- `_finish` is unchanged; `run_llm_rebase` calls `_verify` where it called
  `_fix_regressions`.

`prompt.py`:

```python
def _marker_filter_text(project_dir: Path, request: str, permissions: Sequence[str]) -> str:
```

## ALGORITHM — `_verify`

```
logger.log(run.stage_level, "Verifying no regression...")       # once, engine logger
requests = get_binding(run.project_dir, entry)                  # read once, after the rebase (decision 12)
result = verify_and_fix(run.project_dir, run.pre_sha, requests,
                        lambda r, k, t: _fix_turn(run, r, k, t), run.stage_level)
run.checks_seconds += result.checks_seconds
if result.stop is None: return result.regressions_found, None
return result.regressions_found, _end(run, "rebase_failed",
       f"{result.stop}{_restore_note(run.project_dir, run.pre_sha)}", needs_human=True)
```

`entry` = `"rebase_automated" if run.automated else "rebase"`. An empty
binding → the loop returns at once → push, as today.

## ALGORITHM — `_fix_turn`

```
perms = llm_permissions(project_dir, provider, requests=[request])     # prompt text scope
check_tools, shell_ban = _check_tool_texts(perms)
prompt = _build_regression_fix_prompt({check_tools, test_filter=_marker_filter_text(project_dir, request, perms),
                                       regression_output=regression_text, fix_text=fix_text, shell_ban})
run.fix_turns += 1; grants = bash_grants_of(llm_permissions(project_dir, provider, entry))   # allow-list unchanged
_prompt(run, prompt, f"fix_{run.fix_turns}", grants); run_formatters(...); commit_all_changes(...)  # result ignored, as today
```

## ALGORITHM — `_marker_filter_text`

```
if request != "test@unattended": return ""
if not bash_grants_of(permissions) and bash_grants_of(llm_permissions(project_dir, "claude", requests=[request])): return ""
return get_fragment(load_toolkit(project_dir), "check_instructions.unattended")
```

Drop the now-unused `get_binding` import from `prompt.py` if nothing else
uses it.

## DATA

- Stats: `LlmRebaseStats(len(run.resolved), regressions_found, run.checks_seconds)`.
- Exception handling in `run_llm_rebase` is unchanged. A verification
  `CheckRunError` still ends in "Verification checks failed to run". A
  `get_binding` `ValueError` ends in the generic handler (restore,
  `needs_human`).

## Docstrings (acceptance)

- Engine module docstring and `run_llm_rebase`: the new order (guards →
  rebase → per-request check loop with an on-demand baseline → corroborate
  → push). Requests run in binding order. The test filter is given when the
  failing request is `test@unattended`.
- `checks.py` module docstring: one request per call; the toolkit is loaded
  at the current checkout.
- `LlmRebaseStats`: `regressions_fixed` = distinct regression keys seen
  during the run; `checks_seconds` includes baselines.
- `prompt.py` module docstring and `_marker_filter_text`: permissions of the
  failing request only, and the same scope on both sides of the
  dropped-grants check.

The test-scope sentence in the "Rebase Regression Fix" prompt and the
prompt's first line stay unchanged.

## Tests (write/adjust first)

Fixture `patched` (`tests/rebase_fixtures.py`):

- Patch `check_loop._run_check` with a `MagicMock` (namespace name
  `checks`). `_checked(*keys)` now returns `(set(keys), "")`.
- Patch `rebase_module.get_binding` → `("test@quick",)` (one request by
  default).
- Patch `check_loop.get_latest_commit_sha` → `"rebased"`, distinct from the
  engine's `"presha"`.
- Remove the `_run_all_checks` patch.

Rewrite the call sequences: verification comes first, and a baseline call
follows only when that request has findings. For example, "regression fixed
on attempt 1" becomes
`[_checked(*_REGRESSION), _checked(), _checked()]` (verify, baseline, re-check).
Reset assertions now see the round trip
(`call(tmp_path, "presha")`, `call(tmp_path, "rebased")`) before any
restore.

New or changed engine-level tests:

- A clean rebase runs each request once (two requests bound → two calls, no
  reset); "Running baseline checks" is not logged.
- `check` findings → fix turn without `test` running.
- A baseline that cannot run → `rebase_failed`, `needs_human=True`, detail
  starts with `"Baseline checks failed to run"`, no ERROR record from
  "Verification checks failed to run", no push.
- Dirty tree before the baseline → `needs_human`, reset to `"presha"`, no
  push.
- Failed reset (`patched.reset.return_value = _GIT_FAIL`) → `needs_human`, no
  push.
- `fix_<n>` step names keep one running number across requests.
- The fix prompt uses request-scoped permissions
  (`patched.permissions` called with `requests=[request]`). The session's
  grants come from the entry call.
- `test_outcome_reason_and_detail`: `_baseline_fails` now expects
  `("rebase_failed", True, "Baseline checks failed to run")`.
- `test_engine.py` `_STAGE_LINES`: no baseline line on a clean run.
- `fix_conflict/test_output_lines.py`:
  `"Fixing 1 regression(s) in test@quick (attempt 1/2)..."`.
- `test_prompt.py` `TestMarkerFilterText`: the new signature;
  `"check@standard"` → `""` without loading the toolkit; `"test@unattended"`
  → fragment; dropped grants compared with `llm_permissions(...,
  requests=["test@unattended"])`.
- `test_checks.py` / `test_command_toolkit_binding.py`: drop or port the
  `_run_all_checks` tests to `_run_check`.
- `test_engine_branch_moved.py` / `test_fallback.py` real-git fixtures: patch
  `check_loop._run_check` and `rebase_module.get_binding` instead of
  `_run_all_checks`; update call counts (a clean run is one call per request).
  The `all_checks` fixture in `test_engine_branch_moved.py` keeps its name and
  patches `rebase_module.get_binding` → `("test@quick",)`; step 6 reuses it.
- `test_engine_branch_moved.py::test_foreign_commit_fetched_just_before_the_push`:
  do the foreign push and fetch on the **first** check call (the post-rebase
  verification), not on `all_checks.call_count == 2`. A clean run now makes
  only one check call per request, so there is no second call. The stub takes
  `(project_dir, request)` and returns `(set(), "")`.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement
> step 5 only. First update `tests/rebase_fixtures.py` and the tests listed
> in the step to the new per-request flow, and add the new engine-level
> tests. Then wire `check_loop.verify_and_fix` into
> `src/mcp_coder/workflow_steps/rebase/engine.py` via `_verify` and the new
> `_fix_turn`. Change `_marker_filter_text` in `prompt.py`, remove
> `_run_all_checks` and `FixTexts` from `checks.py`, and update the docstrings
> listed in the step. `engine.py` must stay below 750 lines. Keep the first
> line of the "Rebase Regression Fix" prompt unchanged. Run the project's
> checks; all must pass. Make exactly one commit.
