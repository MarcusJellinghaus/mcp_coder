# Step 1 — vscodeclaude time rule (`inactive_since`)

Phase 1. See `pr_info/steps/summary.md`, section "1. vscodeclaude time rule".

## LLM prompt
> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement step 1 only:
> write the tests first, then the code, then run mypy, ruff and the pytest unit tests of the changed
> modules (CLAUDE.md filter). One commit. Do not touch later steps' scope.

## Goal
A closed session is restarted/deleted only once it has been inactive for at least
`INACTIVE_CONFIRM_SECONDS`, measured from `inactive_since`. `user_requested` skips only that guard.
`apply_assessments` writes/clears the stamp. The hub reopen passes `user_requested=True` so it keeps
working in this commit.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/types.py`
- `src/mcp_coder/workflows/vscodeclaude/detection.py`
- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py`
- `src/mcp_coder/workflows/vscodeclaude/assessment.py`
- `src/mcp_coder/workflows/vscodeclaude/sessions.py`
- `src/mcp_coder/hub/core/actions/sessions.py` (`_open_reopen`, one argument)
- Tests: `tests/workflows/vscodeclaude/test_assessment_layers.py`, `test_assessment_hold.py`,
  `test_cleanup.py`, `test_assessment_orchestration.py`, the `gather_signals` tests (search
  `gather_signals` under `tests/workflows/vscodeclaude/`), the `update_session_pid` tests.

## WHAT
```python
# types.py
class VSCodeClaudeSession(TypedDict):
    ...
    inactive_since: NotRequired[str]  # ISO 8601 UTC; first assessed inactive outside grace

@dataclass(frozen=True)
class DetectionSignals:
    ...                                   # existing fields unchanged
    inactive_seconds: float | None = None # min(age since inactive_since, age_seconds); None = no stamp

@dataclass(frozen=True)
class Transition:
    flipped_to_inactive: bool
    prior_last_active: bool | None
    inactive_seconds: float | None = None
# _flatten: add "inactive_seconds" to the "signals" dict and to the "transition" dict.

# assessment_layers.py
INACTIVE_CONFIRM_SECONDS = 300.0
CONFIRMING_REASON = "inactive less than 5 min, waiting before acting"

def assess_transition(prior_last_active: bool | None, verdict: LivenessVerdict,
                      inactive_seconds: float | None = None) -> Transition
def guard_reason(verdict, transition, action, *, user_requested: bool = False) -> str | None
def decide(verdict, issue_state, transition, git_status, directory_empty,
           *, user_requested: bool = False) -> Decision
def assess_session(..., dirty_reason=None, *, user_requested: bool = False) -> SessionAssessment

# assessment.py
def build_assessments(sessions, cached_issues_by_repo=None, *, fetch_missing=True,
                      decision_log_level=logging.INFO, user_requested: bool = False)
    -> dict[str, SessionAssessment]
```

## HOW
- `assess_session` passes `signals.inactive_seconds` to `assess_transition` and `user_requested` to
  `decide`; `decide` passes `user_requested` to `guard_reason`.
- `build_assessments` passes `user_requested` to `assess_session`.
- `cleanup._retry_to_be_deleted` keeps calling `guard_reason(verdict, transition, DELETE)` — no change;
  it gets the time rule through the transition.
- `would_delete` is unchanged (it ignores guards).
- `sessions.update_session_pid`: when `restarted_at is not None`, also `session.pop("inactive_since", None)`.
- `_store_with_defaults`: **no** change (must not stamp).
- `hub/core/actions/sessions.py` `_open_reopen`: `build_assessments([copy], cache, fetch_missing=False,
  decision_log_level=logging.DEBUG, user_requested=True)`.
- Update the `guard_reason` / `decide` / `assess_transition` / `apply_assessments` docstrings to the
  time rule (no "previous run" wording).

## ALGORITHM
```
# detection.gather_signals (after age_seconds)
since = _age_since(session.get("inactive_since"), snapshot.captured_at)
inactive_seconds = None if since == float("inf") else min(since, age_seconds)

# assessment_layers.guard_reason
if action == DELETE and verdict.rule == NO_WINDOW: return NO_WINDOW_REASON
if user_requested: return None
s = transition.inactive_seconds
if s is None or s < INACTIVE_CONFIRM_SECONDS: return CONFIRMING_REASON
return None

# assessment.apply_assessments, per surviving store session with an assessment
session["last_active"], session["last_active_rule"] = verdict.active, verdict.rule.value
if verdict.active: session.pop("inactive_since", None)
elif not signals.within_grace and "inactive_since" not in session:
    session["inactive_since"] = datetime.now(UTC).isoformat()
```
(Audit behaviour of `apply_assessments` is unchanged in this step; step 6 changes it.)

## DATA
- `Transition.inactive_seconds`: seconds, or `None` (no stamp → guard holds; also the first run after
  upgrade: records get stamped and act N minutes later — conservative migration).
- `_flatten()` output gains `signals.inactive_seconds` and `transition.inactive_seconds`.

## Tests (write first)
- `test_assessment_layers.py`:
  - guard: `inactive_seconds=None` → `CONFIRMING_REASON`; `< 300` → `CONFIRMING_REASON`; `>= 300` →
    `None`; `prior_last_active=False` with `inactive_seconds=None` still holds (old rule gone);
    `NO_WINDOW` + DELETE → `NO_WINDOW_REASON` even with `user_requested=True`;
    `user_requested=True` with `inactive_seconds=None` → RESTART / DELETE pass.
  - Update the existing decision-matrix cases that expect DELETE/RESTART: build `Transition(...,
    inactive_seconds=INACTIVE_CONFIRM_SECONDS)` (or signals with it) instead of relying on
    `prior_last_active=False`.
  - `assess_session` copies `signals.inactive_seconds` into the transition.
- `test_assessment_hold.py`, `test_cleanup.py` (incl. `_retry_to_be_deleted` sparing an entry under
  300 s and retrying one at/over 300 s): update fixtures the same way.
- `gather_signals` tests: no stamp → `None`; stamp 10 min ago, restarted 2 min ago → ~120 s; naive
  `started_at` with aware stamp → no exception; unparseable stamp → `None`.
- `test_assessment_orchestration.py` (`apply_assessments`): inactive outside grace without stamp →
  stamped; inactive with stamp → stamp kept; active → stamp removed; inactive within grace → not
  stamped.
- `update_session_pid` with `restarted_at` removes `inactive_since`; without it keeps it.
- `tests/hub/core/actions/test_sessions_reopen.py`: the reopen re-assessment is called with
  `user_requested=True` (adapt any fake `build_assessments` signature).

## Checks
mypy, ruff, pytest (unit filter) on the changed test files.
