# Step 7: Ask VS Code before acting, and remember the answer

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`, then implement step 7 of
> issue #2046 (section "1. Window detection on macOS": stage 2, Remembered answer, Open
> session; and the limits on asking under "Constraints & Rationale"). Write the tests
> first, then the code.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/`: `macos_windows.py`, `types.py`,
  `detection.py`, `assessment.py`, `cycle.py`, `cleanup.py`, `session_restart.py`
- `src/mcp_coder/hub/core/cycles/`: `interactive_launch.py`, `interactive_ops.py`
- `src/mcp_coder/hub/core/actions/sessions.py`
- Tests: `test_assessment_window_asking.py` (new), `test_macos_windows.py`,
  `test_cycle_hub.py`, `test_detection_boundaries.py`, `test_audit.py`, `conftest.py`;
  `tests/hub/core/cycles/test_interactive_launch.py`, `test_interactive_reconcile.py`,
  `tests/hub/core/actions/test_sessions.py`

## WHAT

```python
# macos_windows.py
class Answer(StrEnum): LISTED, CANT_TELL, FAILED
ASK_AGAIN_SECONDS = 1800.0
def recall(folder: str) -> tuple[Answer, float] | None      # (answer, age seconds)
def remember(folder: str, answer: Answer) -> None
def forget(folder: str) -> None
def clear_window_memory() -> None
# assessment.py
class WindowAsker:                    # one per run
    def __init__(self, may_act: Callable[[VSCodeClaudeSession, SessionAction], bool] | None = None)
    def wants(self, session, assessment) -> bool
    def ask(self, snapshot: DetectionSnapshot) -> None
def build_assessments(..., window_asker: WindowAsker | None = None)
# types.py, DetectionSignals
window_remembered: bool = False
```

## HOW

- `recall` drops `CANT_TELL` / `FAILED` older than `ASK_AGAIN_SECONDS`; `LISTED` stays.
- `gather_signals` on macOS: `closed` -> `forget`; `LISTED` -> `title_match=True`,
  `window_remembered=True`; `CANT_TELL` -> `window_check="cant_tell"`.
- `windows_uncheckable` becomes `not HAS_WIN32GUI and window_check in (None, "cant_tell")`.
- Rename `_title_matches` to `title_matches` (rename tool); the asker uses it.
- `run_launch_cycle`: one asker, passed to the online `build_assessments` only.
  `may_act` is False for `exclude` repos, and for RESTART of `skip` issues.
- `_reconcile`: one asker, passed through `_run_ops` to `_run_op`'s `build_assessments`.
  Not to the initial assessment, the launch-slot count, the sessions source or reopen.
- The hub calls `build_assessments` under `DETECTION_LOCK` (already so).
- Failed-action waits exist only where `assessment.signals.window_check is not None`
  (macOS), so Windows and Linux decisions stay unchanged. The callers that hold the
  assessment call `remember(folder, Answer.FAILED)` under that condition: `cleanup_session`
  and `_delete_run` on a failed `delete_session_folder`, `restart_closed_sessions` on a
  result without a session. `delete_session_folder` itself records nothing.
- Add `window_remembered` to `_flatten` (audit record) and `_log_assessment`.

## ALGORITHM

```
build_assessments: assess all
  if asker and any wants(): asker.ask(snapshot); assess all again
  if asker: window_check is not None and recall == FAILED
            and action in (DELETE, RESTART) -> replace decision by SKIP
  log and return

wants: window_check == "possibly_open", and
  nothing remembered -> action = decision.action
  LISTED, age >= 30 min -> action = decision_after_wait(assess without the remembered title)
  -> action in (DELETE, RESTART) and may_act(session, action)

ask: every stored session with check_window == "possibly_open"
  workspace file missing/unreadable -> CANT_TELL (no call for it)
  else status = cached (<= 60 s) or read_code_status(code_app)
  any title_matches -> remember LISTED
  elif status and status.has_process_list -> forget, but keep a FAILED entry
  else -> remember CANT_TELL
```

A "not listed" answer never removes a `FAILED` entry: a question triggered by another
session must not erase a wait. Only a silent `closed` or Force-delete clears it.

## DATA

Memory: module dict `folder -> (Answer, monotonic time)`; never persisted.
FAILED skip reason: `waiting 30 min after a failed delete or restart`.

## TESTS

- Poll never calls `read_code_status`.
- Listed -> active, also after 30 min when not asked again; one question per 30 min.
- Was listed, then not listed -> 5-minute guard, then asks once more before acting.
- Already inactive 5 min, not listed -> acts in the same run.
- Can't tell -> held, not asked again for 30 min. Missing workspace file -> no call.
- One call serves all "possibly open" sessions of a run.
- Failed delete and failed restart -> no question and no action for 30 min.
- Silent `closed` clears every remembered answer and wait.
- Windows (`window_check` is `None`): a failed delete or restart records no wait, and the
  next run acts again.
- A question triggered by another session, answering "not listed" for a `FAILED` session,
  keeps its wait.
- `window_remembered` appears in the audit record and in the `_log_assessment` line.
- Excluded repo, skipped restart, dirty or held session -> no question.
- Both cycle paths ask; reopen does not.
- An autouse fixture calls `clear_window_memory`.
- Integration tests: none.
