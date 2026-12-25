# Step 9 — Next Action: closed window of a session the cycle will not reopen

Issue #1937, section 6, second table (closed window). See `pr_info/steps/summary.md`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_9.md`. Implement step 9
> only: in `_session_action` (`hub/core/assess/next_action.py`), a closed session of an open
> issue whose status moved on to another status that needs a session, with Launch
> interactive on, no longer reads `reopens automatically` when the cycle cannot replace it:
> VS Code still holds the folder → `old session blocks a new one — close all VS Code
> windows`; git `Error` / `No Git` → the existing `session skipped: <reason>`. Both 👤 and
> yellow. Only the display changes. Write the tests first, then the implementation.
> Finish with one commit containing tests, implementation and doc updates, with all
> checks passing.

## Precondition

Write the new tests first and run them on the unchanged code. If the NO_WINDOW row or the
git `Error` row does not read `reopens automatically` there (i.e. the case cannot be built
with a reopenable session), write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/assess/next_action.py` — new helper `_closed_stale_action`;
  `_session_action` calls it
- `tests/hub/core/assess/next_action_rows.py` — `_assessment` gets a `rule` parameter
- `tests/hub/test_real_data_probe.py` — allowed prefixes: add `"old session blocks"` to
  the `SessionAction.SKIP` entry
- Docs: `docs/hub/data-model.md` and `docs/hub/data-inventory/row-view.md` — the closed
  session rows: the new text, the `session skipped` case, 👤, yellow
- Tests: `tests/hub/core/assess/test_next_action_old_session.py`

## WHAT

```python
OLD_SESSION_BLOCKS = "old session blocks a new one — close all VS Code windows"
OLD_SESSION_BLOCKS_REASON = "old session blocks a new one"
"""Attention reason (yellow) of ``OLD_SESSION_BLOCKS``."""

def _closed_stale_action(
    a: SessionAssessment, on: bool, reopenable: bool, draft: RowDraft
) -> Next | None:
    """Return the text of a closed, reopenable session of a moved-on open issue
    that the Launch interactive cycle will not reopen; ``None`` otherwise."""

# tests/hub/core/assess/next_action_rows.py
def _assessment(*, ..., rule: LivenessRule = LivenessRule.NO_MATCH) -> SessionAssessment: ...
```

## HOW

- Import `NO_WINDOW_REASON` and `decision_after_wait` from
  `mcp_coder.workflows.vscodeclaude.assessment_layers`.
- The new check lives in `_closed_stale_action`, not inline: `_session_action` is close
  to the C901 limit (15), and three more `if`s would exceed it; no `# noqa: C901`.
  `_session_action` gains one branch only, directly before the existing
  `if reopenable:` block:
  `if (closed := _closed_stale_action(a, on, reopenable, draft)) is not None: return closed`.
  All earlier branches (zombie, active, folder gone, dependency hold, Dirty,
  `would_delete`) keep precedence, so local work, Launch interactive off, statuses
  without a session, unassigned issues and the 5-minute wait keep their texts.
- `_assessment(rule=...)`: the inactive verdict uses `rule` instead of the fixed
  `NO_MATCH`.

## ALGORITHM

```
_closed_stale_action(a, on, reopenable, draft):
    st = a.issue_state
    if not (on and reopenable and st.is_open and st.is_stale and not st.unknown):
        return None
    if decision_after_wait(a).reason == NO_WINDOW_REASON:
        draft.raise_attention(Attention.YELLOW, OLD_SESSION_BLOCKS_REASON)
        draft.why.append(OLD_SESSION_BLOCKS); return OLD_SESSION_BLOCKS, TURN_ME
    if a.git_status in ("Error", "No Git"):
        draft.raise_attention(Attention.YELLOW, "session skipped")
        return f"session skipped: {a.decision.reason}", TURN_ME
    return None
```

## DATA

`Next` = `(text, TURN_ME)`; attention yellow; `OLD_SESSION_BLOCKS` also as why line.

## TESTS

- `test_next_action_old_session.py` (closed sessions; `stale=True, eligible=False`, `ON`):
  - `rule=LivenessRule.NO_WINDOW`, git Clean → `OLD_SESSION_BLOCKS`, 👤, yellow,
    why line
  - git `Error`, reason `unverified git status (Error), non-empty` →
    `session skipped: unverified git status (Error), non-empty`, 👤, yellow
  - git `No Git` → `session skipped: …`
  - unchanged texts: Launch interactive off → `double-click Session to reopen`;
    Dirty → `double-click Session to reopen`; stale, Clean, `NO_MATCH` →
    `folder removed …`; eligible (not stale) closed session → `reopens automatically`
- `test_next_action_old_session.py`, unit tests of `_closed_stale_action` called
  directly with an `_assessment(...)` and a fresh `RowDraft` (parametrized):
  - `None` when any guard fails: Launch interactive off, not reopenable, issue closed,
    not stale, unknown facts
  - `None` for a stale, reopenable, Clean `NO_MATCH` session (no NO_WINDOW, git verified)
  - NO_WINDOW → `(OLD_SESSION_BLOCKS, TURN_ME)`, draft attention yellow with
    `OLD_SESSION_BLOCKS_REASON`, why line `OLD_SESSION_BLOCKS`
  - git `Error` / `No Git` (non-empty) → `("session skipped: <reason>", TURN_ME)`, yellow
- `test_next_action.py` and `test_next_action_turn.py` keep passing.
- `tests/hub/test_real_data_probe.py`: opt-in, not run by default; only the prefix list changes.
- Slow / integration tests: none.
