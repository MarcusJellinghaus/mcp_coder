# Summary — Rebase: check before test, baseline only when something fails (#1978)

## Goal

The LLM rebase (`workflow_steps/rebase/engine.py`) runs a full baseline before
the rebase and then every bound request after it, even when an earlier request
already has findings. This change:

- drops the up-front baseline;
- after the rebase, runs the binding's requests **one at a time, in binding
  order** (`check`, then `test`);
- measures the baseline of **one request only**, and only when that request has
  findings, by stepping the branch back to `pre_sha` and forward again;
- starts again at the first request after every LLM fix turn.

Applies to `mcp-coder rebase` (`rebase` binding) and the automated rebase
fallback (`rebase_automated` binding).

## Architectural / design changes

### Flow before → after

Before:

```
guards → baseline (all requests) → rebase + conflicts → verify (all requests)
       → fix loop (all requests, shared attempt count) → corroborate → push
```

After:

```
guards → rebase + conflicts → read request list once (get_binding)
       → check_loop.verify_and_fix:
            for each request in order:
              run it → no findings → next
              findings → baseline of this request (kept per request) → subtract
              nothing left → next
              regressions → LLM fix turn → start again at the first request
       → corroborate → push
```

### New module `workflow_steps/rebase/check_loop.py`

Holds the check loop, so `engine.py` (725 lines, CI limit 750) shrinks. It
does **not** import `engine.py`; the engine passes its LLM fix turn in as a
callback.

- `verify_and_fix(project_dir, pre_sha, requests, fix_turn, stage_level) -> LoopResult`
- `LoopResult(stop: str | None, regressions_found: int, checks_seconds: float)`
- `_RequestState(attempts, last_text, baseline)` per request, keyed by the
  request string.
- `_baseline(...)`: the git round trip (read HEAD → clean check → reset to
  `pre_sha` → run the request → reset forward). It returns the baseline keys
  or a stop text.
- `_MAX_FIX_ATTEMPTS = 2` moves here from the engine. The attempt count and
  the stall guard are per request.

### One stop path

The loop only returns a stop text. The engine always adds
`_restore_note(pre_sha)` and ends with `rebase_failed` + `needs_human`. That
covers unfixed regressions, an unreadable HEAD, a dirty tree, a failed reset
and a baseline that cannot run. When the baseline cannot run, the branch is
already at `pre_sha`, so the restore is a no-op reset that also yields the
usual "; pre-rebase state restored" suffix. A `CheckRunError` of the baseline
is caught inside the loop and never reaches the engine's "Verification checks
failed to run" handler. A `CheckRunError` of a verification run still does.

### Per-request checks and permissions

- `checks._run_check(project_dir, request) -> (keys, fix_text)` replaces
  `_run_all_checks`. The `FixTexts` alias goes: one request has one fix text.
  The toolkit is loaded on every call, so a baseline loads it at `pre_sha`.
- `toolkit_runner.llm_permissions(..., requests=)` scopes permissions to the
  given requests instead of an entry's binding.
- The fix prompt's check tools, shell ban and test filter come from the
  **failing request's** permissions. The session's Bash grants (allow-list)
  still come from the whole binding entry.
- `prompt._marker_filter_text(project_dir, request, permissions)` gives the
  filter only when `request == "test@unattended"`. Its dropped-grants check
  compares the same single-request scope on both sides.

### Smaller moves

- `_is_clean` moves from `engine.py` to `git_only.py`, next to `_reset_hard`,
  so both the engine and the loop can use it.
- `_Run.fix_turns` gives the `fix_<n>` step names: one running number per
  rebase.
- `LlmRebaseStats.regressions_fixed` = number of distinct regression keys
  seen during the run.

### Behaviour changes (intended)

- A baseline that cannot run now ends with `needs_human` (exit 1 instead of
  2), because the rebase has already happened. The text still starts with
  "Baseline checks failed to run: ".
- A broken toolkit config is now noticed after the conflicts are resolved,
  not before.
- Log lines:
  - "Running baseline checks for <request>..." is logged only when a
    baseline runs.
  - "N pre-existing failure(s) in the <request> baseline — these will not
    block the rebase" is logged only when that baseline has failures.
  - "Fixing N regression(s) in <request> (attempt a/2)..." names the
    request.
  - "N unfixed regression(s)" is unchanged and counts the failing request
    only.
- During a manual `mcp-coder rebase`, the folder shows the old commit while a
  baseline runs.

## Files

Created:

- `src/mcp_coder/workflow_steps/rebase/check_loop.py`
- `tests/workflow_steps/rebase/test_check_loop.py`

Modified:

- `src/mcp_coder/utils/toolkit_runner.py` (`llm_permissions(requests=)`)
- `src/mcp_coder/workflow_steps/rebase/checks.py` (`_run_check`; remove
  `_run_all_checks`, `FixTexts`)
- `src/mcp_coder/workflow_steps/rebase/git_only.py` (`_is_clean`,
  `LlmRebaseStats` docstring)
- `src/mcp_coder/workflow_steps/rebase/engine.py` (wire the loop, remove
  `_baseline` / `_run_checks` / `_fix_regressions`, docstrings)
- `src/mcp_coder/workflow_steps/rebase/prompt.py` (`_marker_filter_text`,
  docstrings)
- `tests/rebase_fixtures.py` (`patched` fixture)
- `tests/utils/test_toolkit_permissions.py`
- `tests/workflow_steps/rebase/test_checks.py`,
  `test_command_toolkit_binding.py`, `test_engine.py`,
  `test_engine_regression.py`, `test_engine_safety_net.py`,
  `test_engine_branch_moved.py`, `test_fallback.py`, `test_prompt.py`
- `tests/workflows/fix_conflict/test_output_lines.py`
- `docs/configuration/toolkits.md`, `docs/architecture/toolkit-interface.md`,
  `docs/architecture/architecture.md`, `docs/cli-reference.md`

## Steps

1. `llm_permissions(requests=)`
2. `checks._run_check`
3. Move `_is_clean` to `git_only.py`
4. `check_loop.py` (standalone, unit-tested)
5. Wire the loop into the engine, request-scoped fix prompt, fixture and
   engine test rewrites
6. Remove `_run_all_checks` / `FixTexts`; port their tests to `_run_check`
7. Real-git round-trip test (`git_integration`, in `test_engine_branch_moved.py`)
8. Docs
