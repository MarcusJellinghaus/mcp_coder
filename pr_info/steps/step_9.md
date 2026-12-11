# Step 9 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_9.md`). Steps 1–8 are done. Update the docs below to describe the
behaviour as built: what the code does, not what changed. One commit.

## WHERE / WHAT

- `docs/hub/data-model.md` §4.10: a row is an issue **or** a PR without an issue row;
  `RowView.kind`; PR-row key `(repo, PR number)`.
- `docs/hub/data-inventory/row-view.md`: `kind`; the PR-row fields and empty columns;
  the `unlinked_prs` selector.
- `docs/hub/data-inventory/pr.md`:
  - the inverse lookup;
  - the `OPEN_PRS` global fact (`OpenPrs`, `PrRowData`, `open_numbers`);
  - `assess_open_pr` (no watermark: only unresolved threads and standing
    changes-requested reviews count);
  - the `for #N` hint sources;
  - the `draft` flag on PR rows only;
  - request cost per mode.
- `docs/hub/data-inventory/work-groups.md`: the Pull requests without issue group (key
  `("", -1)`), after the issue groups, pinned last under a sort, with Favourites lifted
  out of it.
- `docs/hub/data-inventory/hub-memory-and-settings.md`:
  - `prs.unlinked` (`mine` / `all` / `none`, default `mine`, invalid → `mine`, a change
    refreshes `pr_health`);
  - `favourites.local` may hold PR numbers, and the prune rule.
- `docs/hub/architecture.md`: the PR-row publish stage (`pr_rows.py`) and `pr_health`
  serving every shown repo.
- `docs/hub/requirements.md`: the rule "with All, every open PR of a shown repo is
  visible"; the View → Pull requests without issue submenu; issue-only actions are not
  offered on PR rows.

## Checks

- `mcp__mcp-workspace__check_file_size` (no doc over the limit).
- `mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>], extra_args=["tests/docs"])`
  if a docs test folder exists; otherwise skip.
