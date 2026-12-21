# Step 4 — `check_loop.py`: per-request check loop with on-demand baseline

See [summary.md](./summary.md), sections "New module", "One stop path".
In this step the module is standalone and unit-tested; step 5 wires it into
the engine.

## WHERE

- New `src/mcp_coder/workflow_steps/rebase/check_loop.py`
- New `tests/workflow_steps/rebase/test_check_loop.py`

Imports allowed: `.checks` (`CheckRunError`, `FailureKey`, `_format_failure_keys`,
`_run_check`), `.git_only` (`_is_clean`, `_reset_hard`),
`mcp_coder.mcp_workspace_git.get_latest_commit_sha`, `OUTPUT`. **Never**
`.engine`.

## WHAT

```python
_MAX_FIX_ATTEMPTS = 2  # /rebase abort rule 5, per request

FixTurn = Callable[[str, str, str], None]
"""(request, regression text, fix text): one LLM fix turn plus format and commit."""

@dataclass(frozen=True)
class LoopResult:
    stop: str | None          # stop text; None = every request clean
    regressions_found: int    # distinct regression keys seen
    checks_seconds: float     # wall time of every check run incl. baselines

@dataclass
class _RequestState:
    attempts: int = 0
    last_text: str | None = None
    baseline: set[FailureKey] | None = None   # kept: each baseline runs at most once

def verify_and_fix(project_dir: Path, pre_sha: str, requests: Sequence[str],
                   fix_turn: FixTurn, stage_level: int) -> LoopResult: ...

def _baseline(project_dir: Path, pre_sha: str, request: str, stage_level: int,
              check: Callable[[str], tuple[set[FailureKey], str]]) -> set[FailureKey] | str: ...
```

## ALGORITHM — `verify_and_fix`

```
states = {r: _RequestState() for r in requests}; seen = set(); i = 0
while i < len(requests):
    request, state = requests[i], states[request]; keys, fix_text = check(request)  # check = timed _run_check
    if keys and state.baseline is None: b = _baseline(...); if str: return LoopResult(b, ...); state.baseline = b
    regressions = keys - (state.baseline or set())
    if not regressions: state.last_text = None; i += 1; continue     # attempts kept
    seen |= regressions; text = _format_failure_keys(regressions)
    if state.attempts >= _MAX_FIX_ATTEMPTS or text == state.last_text: return stop f"{len(regressions)} unfixed regression(s)"
    state.last_text = text; state.attempts += 1; log "Fixing N regression(s) in <request> (attempt a/2)..."; fix_turn(request, text, fix_text); i = 0
return LoopResult(None, len(seen), seconds)
```

The "Fixing N regression(s) in <request> (attempt a/2)..." line is logged at
`OUTPUT` level, as in today's `_fix_turn`, so that step 5's assertion in
`fix_conflict/test_output_lines.py` holds.

`check` is a closure inside `verify_and_fix` that calls `_run_check` and adds
its wall time to a `nonlocal seconds`, also when it raises. A verification
`CheckRunError` propagates; the engine handles it.

## ALGORITHM — `_baseline`

```
head = get_latest_commit_sha(project_dir);     None  → "could not read HEAD before the <request> baseline"
not _is_clean(project_dir)                      → "working tree not clean before the <request> baseline"
not _reset_hard(project_dir, pre_sha)           → "could not reset to the pre-rebase commit for the <request> baseline"
log(stage_level, "Running baseline checks for %s...", request)
try keys, _ = check(request) except CheckRunError as exc → f"Baseline checks failed to run: {exc}"   # stays at pre_sha
not _reset_hard(project_dir, head)              → "could not return to the rebased commit after the <request> baseline"
if keys: log(OUTPUT, "%d pre-existing failure(s) in the %s baseline — these will not block the rebase", ...)
return keys
```

Any other exception propagates with the branch at `pre_sha` (decision 2).
The fix prompt uses the verification run's `fix_text`, never the baseline's.

## DATA

`LoopResult` as above. The stop texts are plain; the engine appends the
restore note (step 5).

## Tests (write first) — `test_check_loop.py`

Patch on the `check_loop` module: `_run_check` (side effects per call),
`get_latest_commit_sha` → `"rebased"`, `_is_clean` → `True`, `_reset_hard` →
recording mock returning `True`. `fix_turn` is a `MagicMock`. Requests
default to `["check@standard", "test@quick"]`.

- All clean → each request runs once, no baseline, no reset, `stop is None`,
  `regressions_found == 0`.
- `check` findings → baseline of `check` only, then a fix turn **before**
  `test` ever runs; after the fix, the loop restarts at `check`.
- Findings that are all pre-existing → no fix turn, next request runs;
  `regressions_found == 0`; the "pre-existing" line names the request.
- A baseline runs at most once per request (the same request fails twice →
  one baseline round trip).
- Round trip: `_reset_hard` is called with `"presha"`, then `"rebased"`.
- HEAD unreadable / dirty tree → stop text, `_reset_hard` not called, no
  check run for the baseline.
- First reset fails → stop; second reset fails → stop.
- Baseline `CheckRunError` → stop text starts with
  `"Baseline checks failed to run: "`; no reset forward.
- Verification `CheckRunError` propagates.
- Stall guard: the same regression text twice → stop after one fix turn.
- Attempt cap per request: `check` uses 2 attempts, while `test` still gets
  its own 2.
- A finding that comes back after a later fix gets its remaining attempt:
  `check` regression A → fix → clean → `test` regression → fix → `check`
  regression A again → a second fix turn runs (no stall).
- `fix_turn` receives `(request, sorted key text, verification fix_text)`.
- `regressions_found` counts distinct keys across requests.
- Empty `requests` → `LoopResult(None, 0, 0.0)`-like result, no calls.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement
> step 4 only. Write `tests/workflow_steps/rebase/test_check_loop.py` first,
> then create `src/mcp_coder/workflow_steps/rebase/check_loop.py` with
> `verify_and_fix`, `_baseline`, `LoopResult`, `_RequestState`, `FixTurn` and
> `_MAX_FIX_ATTEMPTS` as specified. Do not import `engine.py` and do not wire
> the module into the engine yet. Give the module a docstring describing the
> order, the per-request baseline round trip and the stop texts. Run the
> project's checks; all must pass. Make exactly one commit.
