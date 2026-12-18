# Step 11 — Docs

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_11.md`) only. Docs only; the code of steps 1–10 is the
source of truth, so read it before writing. One commit.

## WHERE
- `docs/hub/requirements.md`
- `docs/hub/data-model.md`
- `docs/hub/data-inventory/row-view.md`

## WHAT
`requirements.md`:
- **R-01**: the Active view also lists open issues without any status label
  (and without an `ignore_status` label); they are yellow, Status `—`,
  Next Action `no status label — add status-01`.
- **R-10**: column list gains **Turn** (between Session and Next Action,
  visible by default, sortable, filterable, glyphs 👤 👥 ⏳ 🤖 ⏸ ✓, the
  tooltip says the meaning). Session texts: `missing` → `folder gone`. The
  Session tooltip shows the `Decision:` line and the 5-minute rule.
- **R-21**: ⏸ is shown in the Turn column (ignore label or open blocker),
  not in the Issue cell; the Issue tooltip keeps the label lines; 🛑 stays
  on the Title.
- **R-23**: rank 1 needs an open issue.

`data-model.md`:
- The `next_action, why` row: in the Next Action order, an active session of
  a closed / merged / moved-on issue reads `<what> — close VS Code[; tail]`
  (before `continue in VS Code`); a gone folder reads the three
  `nothing to do — …` / `new session starts shortly` texts with no attention;
  `folder removed within ~N min` / `after 5 min closed` / `on the next run`
  replaces `folder will be removed`; `no status label — add status-01` sits
  in the `fix status labels` slot; every text comes with a Turn glyph in
  `TURN_CELL`.
- The `cells` / `SESSION_CELL` row: `decision_lines`; Session text `folder gone`.
- New cell row `TURN_CELL` (`str` glyph, set by `next_action` and by
  `build_pr_rows`; context rows only ⏸ when held).
- The `held` row: ⏸ moves to the Turn column.
- The `priority` row: `kept_merged` also ranks closed rows with one live
  active session last and resets their attention.
- `PrRowData.requested_reviewers` where `PrRowData` is described.

`data-inventory/row-view.md`: `next_action` sources gain
`decision_after_wait`; add the `TURN_CELL` cell.

Keep existing style: no change history, no issue numbers in the prose.
