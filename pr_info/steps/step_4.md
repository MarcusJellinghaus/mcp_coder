# Step 4 — Next Action texts

## LLM prompt
Read `pr_info/steps/summary.md` and the §2 table of issue #1661 (`github_issue_view(1661)`), then implement this step (`pr_info/steps/step_4.md`). Steps 1–3 are done: `SessionAssessment.dirty_reason`, `would_delete` (vscodeclaude `assessment.py`), `SessionCell.dirty_reason` / `launch_interactive` / `queued`, and `StatusInfo.step` exist. This step changes only the hub Next Action texts. Write the tests first, then the code. Run format, mypy, ruff, and pytest with the unit filter on the test files below. Also run `tests/hub/test_real_data_probe.py` with `markers=["hub_probe_integration"]` only if it runs locally without network; otherwise just keep it type-correct. Make one commit.

## WHERE
- `src/mcp_coder/hub/core/assess/next_action.py` — rewrite `_action`; `order = 330`
- `src/mcp_coder/hub/core/assess/__init__.py` — move `NextActionContributor()` to the end of `CONTRIBUTORS`
- `src/mcp_coder/hub/core/assess/awaiting_blocker.py` — stop writing `next_action`; delete `_waiting`, `_ref_text`, `_SHOWN`; update the module docstring
- `src/mcp_coder/hub/core/assess/hold.py` — docstring: "before ``next_action`` (330)"
- Tests:
  - `tests/hub/core/assess/test_next_action.py`
  - `tests/hub/core/assess/test_awaiting_blocker.py`
  - `tests/hub/core/assess/test_hold.py`
  - `tests/hub/test_awaiting_blocker_loop.py`
  - `tests/hub/core/test_engine_sessions.py`
  - `tests/hub/test_real_data_probe.py`

## WHAT

`next_action.py` (module docstring: the text step, ordered after `interactive_session`; the §2 table):
```python
def _hold_text(key: IssueKey, reasons: Sequence[HoldReason]) -> str
def _session_action(part: SessionPart, cell: SessionCell, draft: RowDraft, key: IssueKey) -> str
def _action(facts, ctx, draft, fact, parts, row, cell) -> str
class NextActionContributor:  name = "next_action"; order = 330
```
The contributor reads `cell = draft.cells.get(SESSION_CELL.name)`; `SessionCell` is always set at 310. It keeps appending the `to_explain()` why-lines of the live parts.

## ALGORITHM

`_hold_text`:
```
refs = blocker_refs(key, reasons)
if refs → "on hold: blocked by " + ", ".join(refs)
first = reasons[0] if reasons else None
LabelHold → f"on hold: label {first.text}"; other → f"on hold: {first.text}"; none → "on hold"
```

`_action` (first match wins; Y = yellow, R = red, DR = dark red, raised with `draft.raise_attention`):
```
fact error, or (row and row.folder is None and sessions unknown) → Y "retrying — see tooltip"
    why-line: f"sessions error: {fact.error}" when the fact has an error, else "sessions unknown"
    so the error stays visible in the Next Action tooltip
len(live parts) >= 2 → DR "close the extra sessions"            (keep reason "2+ sessions for this issue")
one live part → _session_action(...)
status None and status_labels → "fix status labels"            (DR already raised by `status`)
draft.held → _hold_text(...); for status-01b add why "re-analysis once it closes" only when a BlockerHold is among draft.hold_reasons (not for a label-only hold)
status.internal_id == "merged" → "merged"
category bot_busy → f"bot: {step} running" (step None → "bot: running")
category bot_pickup → "bot: queued"; why: repo not in cycle_repos("bot", …) → append LAUNCH_BOT_OFF (import from .jenkins_mismatch) unless draft.why already has it; else "waits for the Launch bot"
status and not status.session_eligible (human status, e.g. status-10) → "waiting for merge"
row.kind needs_branch → Y "link a branch"
row.kind create_untrusted → Y "your turn: review only (untrusted body)"
row.kind create → cell.launch_interactive: (cell.queued → "queued: no free session slot" else f"your turn: {step} — session starts"); off → f"your turn: {step}"
assignment none → "assign to a human"; me → f"your turn: {step}" (no step → "your turn"); other → "waiting for " + ", ".join(f"@{a}")
```

`_session_action(part)` with `a = part.assessment`, `st = a.issue_state`, `on = cell.launch_interactive`, `reopenable = cell.refusal in (None, NO_LAUNCH_REFUSAL)`:
```
a.decision.action == INVESTIGATE_ZOMBIE → R "close the stray VS Code window"
a.verdict.active → "continue in VS Code"
a.git_status == "Missing" → Y "entry is cleaned up automatically"; off → why "Launch interactive is off for this repo — the entry stays until it is on"
st.dependency_blocked and st.is_eligible → _hold_text(key, draft.hold_reasons)
a.git_status == "Dirty": reopenable → "double-click Session to reopen";
    not st.unknown and not st.is_eligible → Y ("commit/push or discard changes" if reason in (None, "uncommitted") else "push or drop local commits/stash")
would_delete(a): on → "folder will be removed"; off and not reopenable → "remove folder (right-click)"
reopenable → on: "reopens automatically"; off: "double-click Session to reopen"
a.decision.action == SKIP → Y f"session skipped: {a.decision.reason}"
fallback → f"session: {a.decision.reason}"
```
Stale clean closed session: on → `folder will be removed`; off → falls to `double-click Session to reopen` (the issue's row precedence).

`awaiting_blocker.py`: `contribute` keeps only the released branch (`blocked_by_open == 0`, no ignore label): the why-lines `_released(...)` (me) / `assign to re-analyse` (none). The order stays 320.

## DATA
- `RowView.next_action` — one text from the §2 table.
- Attention levels as in that table; reason strings are short, e.g. `stray VS Code window`, `session folder missing`, `session folder has local work`, `session skipped`, `sessions unknown`, `linked branch missing`, `untrusted issue body`.

## Tests
`test_next_action.py`: one test per chain entry (parametrize where natural), each asserting `next_action` and `attention`:
- zombie, open, missing (on / off why-line), blocked with session
- dirty reopenable; dirty no-longer-needed, uncommitted and unpushed
- would delete on / off; stale on / off; reopenable on / off
- skip (`unverified git status`)
- 2+ sessions, retrying (a fact error puts `sessions error: <error>` into `why`; unknown sessions put `sessions unknown`)
- fix status labels, held label, held blocker (short ref), 01b why-line for a blocker hold; a `status-01b` row held only by an ignore label (`on hold: label wait`) gets no `re-analysis once it closes` why-line
- merged, bot running with step, bot queued (both why-lines); with the Launch bot off and a jenkins_mismatch "waiting" result, `why` contains `LAUNCH_BOT_OFF` exactly once
- waiting for merge for another user's `status-10`
- link a branch, untrusted, create on / queued / off
- assign to a human, your turn with and without step, waiting for @x
- the contributor spec: `next_action` at 330 is the last contributor

Update the expectations in `test_awaiting_blocker.py`, `test_hold.py`, `test_awaiting_blocker_loop.py` and `test_engine_sessions.py` to the new texts.

`test_real_data_probe.py`: replace `next_action == StatusRow.action` with a kind check: a dict from `StatusRow.kind` to the allowed next-action prefixes, e.g.
- `create` → (`your turn`, `queued`)
- `KEEP_ACTIVE` → (`continue in VS Code`)

`DUPLICATE_SESSIONS` becomes `"close the extra sessions"`.
