# Summary — #1919: hub rows show who acts next

Part of epic #1918. Issue: "rows show who acts next — session vs closed issue,
Turn column, issues without status".

## Goal

1. **Session rows tell the truth.** A closed, merged or "status moved on" issue
   beats its open VS Code window in Next Action. Merged and closed rows are
   ranked and coloured like kept merged rows. The Session tooltip gets a
   readable `Decision:` line. The delete text says when. A session whose
   folder is gone reads `folder gone` and gets no colour.
2. **Turn column.** A narrow column between Session and Next Action shows one
   glyph per row for who acts next: 👤 👥 ⏳ 🤖 ⏸ ✓. ⏸ moves out of the Issue
   cell into this column.
3. **Issues without a status label** are listed in the Active view: yellow,
   Status `—`, Next Action `no status label — add status-01`.

## Decisions taken in analysis

| Topic | Decision |
|---|---|
| Out-of-date session texts | `<what> — close VS Code` + tail. `<what>` is `merged` / `closed` / `status moved on`. Tail: `; folder kept (local work)` when the folder is dirty; `; folder is then removed` when Launch interactive is on and the folder is clean (or empty); otherwise no tail, plus the why-line `SUPERSEDED_OFF_WHY` when Launch interactive is off. |
| Which sessions count as out of date | Exactly one live session, `verdict.active`, issue facts known, and the issue is closed, or open with `is_stale or is_ineligible`. Not the zombie case, not 2+ sessions, not unknown sessions. |
| Turn of those rows | 👤 (you close VS Code). |
| Merged / closed treatment | Done by `kept_merged` for a non-context row whose issue is closed and that has exactly one live active session (folder present, so not the stray-window case; issue facts known): attention reset, `KEPT_RANK`. No greying, no Dismiss (those depend on the `kept_merged` selector and stay unchanged). Closed *inactive* session rows keep their behaviour (e.g. the yellow "local work"). |
| Priority rank 1 | Also needs `issue["state"] == "open"`, for every row. |
| Merged detection | One helper `is_merged_issue` in `assess/next_action.py`, next to `MERGED_ID`; `select_kept_merged` uses it too. |
| Decision line source | `decision_after_wait(assessment)` in `assessment_layers.py` = `decide(..., user_requested=True)`. That is the real decision without the 5-minute time guard; the NO_WINDOW guard, unknown facts and HOLD still apply. `would_delete` uses it. |
| Delete timing | `n = ceil((300 - s + 180) / 60)`, i.e. the wait plus one 3-minute cycle: `folder removed within ~n min`. No stamp (`s is None`): `folder removed after 5 min closed`. `s >= 300`: `folder removed on the next run`. |
| No-status text | Literal constant `no status label — add status-01`. |
| Turn of texts the mapping does not name | `retrying — see tooltip`: no turn (empty). `session skipped: …`, `session: …`, `continue in VS Code`, `double-click Session to reopen`: 👤. |
| Turn storage | `TURN_CELL: CellKey[str]` holding the glyph, set by `NextActionContributor` from the same branch that picks the text. It is not the `whose_turn` contributor or the `WHOSE_TURN` cell (used by `hub/core/watch`), which stay unchanged. |

## Architecture / design changes

- **No new contributor and no new assess module.** The out-of-date flag is
  not needed before `next_action` (330):
  - `priority` only needs the open check (moved-on rows are either ineligible
    or legitimately rank 1 at their new human step);
  - `kept_merged` only needs "closed issue + one live active session with
    its folder present and known issue facts" (`has_active_session(facts)`
    in `assess/kept_merged.py`; the stray-window case keeps its rank).
- **Next Action returns pairs.** Every text helper in `assess/next_action.py`
  returns `(text, turn)`. `_action` gains no new branch: the new no-status
  text joins the `fix status labels` branch in a helper `_label_problem`.
  `_session_action` has no noqa but already sits at the C901 limit of 15,
  so it gains no branch either: its existing active branch calls
  `_active_session_action` (step 8: out-of-date text, else `continue in VS
  Code`) and its existing Missing branch calls `_folder_gone_action`
  (step 9). The timing text replaces a return value in place (step 10).
  The C901 noqa on `_action` stays as it is.
- **Turn glyph constants** (`TURN_ME`, `TURN_OTHERS`, `TURN_BOT_WAIT`,
  `TURN_BOT`, `TURN_HOLD`, `TURN_DONE`) and `TURN_CELL` live in
  `assess/next_action.py`. Meanings and the sort order live only in the new
  `columns/turn.py`; the legend reuses them.
- **PR rows** set `TURN_CELL` in `pr_rows.py` from the new
  `PrRowData.requested_reviewers` field (default `()`).
- **Session cell** text `missing` → `folder gone`. A new
  `SessionCell.decision_lines` field holds the `Decision:` line, plus the
  5-minute rule line when the decision is a delete. The Session tooltip
  appends them.
- **Selection:** `is_active_status([])` returns `True`, so open issues
  without a status label (and without an `ignore_status` label, handled
  earlier in `select_active`) are active.
- **Status contributor** raises yellow `NO_STATUS_REASON` ("no status label")
  on open, non-context rows without any `status-*` label or `ignore_status`
  label. The Status cell shows `—` when that reason is present.

## Files

### Created
- `src/mcp_coder/hub/core/columns/turn.py` — `TURN_COLUMN`, `TURN_MEANINGS`, `TURN_ORDER`
- `tests/hub/core/columns/test_turn.py`
- `tests/hub/core/assess/test_next_action_turn.py`
- `tests/hub/core/assess/test_next_action_superseded.py`
- `tests/hub/core/assess/test_session_decision.py`

### Modified
- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py` — `decision_after_wait`
- `src/mcp_coder/hub/core/assess/next_action.py` — turn pairs, `TURN_CELL`, `is_merged_issue`, out-of-date / folder-gone / timing texts, no-status text
- `src/mcp_coder/hub/core/assess/kept_merged.py` — `has_active_session`, kept treatment for closed rows with an active session
- `src/mcp_coder/hub/core/assess/priority.py` — open check for rank 1
- `src/mcp_coder/hub/core/assess/status.py` — `NO_STATUS_REASON`
- `src/mcp_coder/hub/core/assess/interactive_session.py` — `folder gone`, `decision_lines`
- `src/mcp_coder/hub/core/rows/basic.py` — `is_active_status`
- `src/mcp_coder/hub/core/rows/merged.py` — uses `is_merged_issue`
- `src/mcp_coder/hub/core/columns/__init__.py` — registers `TURN_COLUMN`
- `src/mcp_coder/hub/core/columns/basic.py` — ⏸ out of the Issue cell; Status `—`
- `src/mcp_coder/hub/core/columns/session.py` — tooltip appends `decision_lines`
- `src/mcp_coder/hub/core/legend.py` — ⏸ entry removed from Issue; six Turn entries
- `src/mcp_coder/hub/ui/legend.py` — yellow examples
- `src/mcp_coder/hub/core/pr_rows.py` — Turn on PR rows
- `src/mcp_coder/hub/core/sources/open_prs.py` — `PrRowData.requested_reviewers`
- `src/mcp_coder/hub/core/sources/pr_health.py` — fills `requested_reviewers`
- Tests: `tests/workflows/vscodeclaude/test_assessment_layers_decide.py`,
  `tests/hub/core/assess/test_next_action.py`, `test_next_action_status.py`,
  `test_kept_merged.py`, `test_priority.py`, `test_status.py`,
  `test_interactive_session.py`, `tests/hub/core/rows/test_basic.py`,
  `tests/hub/core/rows/test_merged.py`, `tests/hub/core/columns/test_basic.py`,
  `tests/hub/core/columns/test_session.py`, `tests/hub/core/columns/test_filter_values.py`,
  `tests/hub/core/test_legend.py`, `tests/hub/core/test_pr_rows.py`,
  `tests/hub/ui/test_legend.py`, `tests/hub/ui/test_link_cells.py`,
  `tests/hub/test_real_data_probe.py`
- Docs: `docs/hub/requirements.md`, `docs/hub/data-model.md`,
  `docs/hub/data-inventory/row-view.md`

## Steps

1. `decision_after_wait` in the assessment layers
2. Turn cell set by Next Action (existing texts)
3. Turn column
4. Turn on PR rows without an issue
5. ⏸ leaves the Issue cell; Turn symbols in the legend
6. Issues without a status label
7. Priority rank 1 only for open issues
8. Out-of-date active sessions (merged / closed / status moved on)
9. Folder gone
10. Session tooltip `Decision:` line and delete timing
11. Docs
