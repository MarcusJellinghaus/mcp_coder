# Step 7 — Session column and cell

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/core/assess/interactive_session.py` (`SessionCell`, contributor)
- `src/mcp_coder/hub/core/assess/next_action.py` (drop the Folder / Git / VS Code why-lines)
- `src/mcp_coder/hub/core/columns/base.py` (`refusal` field), new `src/mcp_coder/hub/core/columns/session.py`, `columns/__init__.py`
- `src/mcp_coder/hub/ui/main_window.py` (`_on_double_click` refusal, `_show_message`)
- Tests: `tests/hub/core/assess/test_interactive_session.py`, `tests/hub/core/assess/test_next_action.py`, new `tests/hub/core/columns/test_session.py`, `tests/hub/ui/test_window_actions.py`
- Docs: `docs/hub/open-decisions.md` D-03 (Folder / Git / VS Code now in the Session column tooltip), `docs/hub/requirements.md` R-10, `docs/hub/data-inventory/session.md`

## WHAT
- `SessionCell` new fields: `known: bool`, `text: str`, `lines: tuple[str, ...]`, `refusal: str | None`.
- `SessionCell.folder` and `SessionCell.git` come from the single live part (`live[0]` when exactly one live part), the same part that supplies the text and the refusal — so one live session plus a `.to_be_deleted` sibling has a valid folder and git. `open_mode` logic otherwise unchanged in this step.
- `_session_text(known: bool, parts: Sequence[SessionPart]) -> str`
- `_session_lines(parts: Sequence[SessionPart], status_row: StatusRow | None) -> tuple[str, ...]`
- `ColumnSpec.refusal: Callable[[RowView], str | None] | None = None`
- `SESSION_COLUMN = ColumnSpec(id="session", header="Session", order=47, width=90, default_visible=True, parts=frozenset({SESSIONS.name}), text=…, sort_key=…, background=…, tooltip=…, double_click=(), filter_values=…, refusal=…)` — no double-click action yet; step 8 sets `(SHOW_SESSION.id, REOPEN_SESSION.id)`. `OPEN_SESSION` is never a Session double-click action: it also applies in `"launch"` / `"intervention"` modes (rows without a session), and an empty Session cell must do nothing (issue §5).
- `HubMainWindow._show_message(self, text: str) -> None` — `statusBar().showMessage(text, _STATUS_TIMEOUT_MS)` for now (step 10 moves it to the footer); `_action_done` uses it too.

## HOW
- Contributor: `live = [p for p in parts if not p.to_be_deleted]`; the text and lines use the sole live part. `refusal = reopen_refusal(live[0].assessment, facts.key[1])` when exactly one live part that is not active, else `None` (import from `workflows/vscodeclaude/session_reopen.py`).
- Session column reads only `SESSION_CELL`: text = `cell.text`, sort key = text, filter value = `(cell.text,)`, tooltip = `cell.lines` plus `"Not reopenable: <refusal>"`, refusal = `cell.refusal`.
- `_on_double_click`: no applicable action → `spec.refusal(row)` → `_show_message(text)` when not empty.
- `NextActionContributor`: remove the three why-lines (docstring too).

## ALGORITHM
```
if not known: "?"
if not parts: ""
live = [p for p in parts if not p.to_be_deleted]
if not live: "deleting"
if len(live) >= 2: f"{len(live)} sessions"
a = live[0].assessment
"▶ open" if a.verdict.active else "missing" if a.git_status == "Missing" else "dirty" if a.git_status == "Dirty" else "closed"
```
Lines per part: `Folder: <folder>` (+ ` (to be deleted)`), `Git: <git_status>`, `VS Code: <status_row.vscode>` for the sole live session when a status row exists, else `open` / `closed` from the verdict.

## DATA
Values: `▶ open`, `closed`, `dirty`, `missing`, `N sessions`, `deleting`, `?`, `""`.

## Tests
- One live + one `.to_be_deleted` → the live session's state, and `cell.folder` / `cell.git` are the live part's folder and git status (not `None`); all `.to_be_deleted` → `deleting`; unknown summary → `?`; active dirty → `▶ open`; context rows get the cell.
- Next Action tooltip no longer contains `Folder:`.
- Session column: tooltip lines, filter values; the column-order test from step 1 becomes `repo, issue, title, status, pr, jenkins, session, next_action` (the default-visible order).
- UI: double-click on a refused Session cell shows the refusal text; nothing is sent to the engine.
- UI: double-click on an empty Session cell of a row whose `open_mode` is `"launch"` (and one with `"intervention"`) sends no action and shows no message.

## Commit
`feat(hub): Session column with folder, git and VS Code tooltip`
