# Step 9 — Docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md` only (steps 1–8 are done; the code is final).
> Update the docs to match the code. There are no code changes, so no new tests: run `run_pytest_check` once with the full unit marker filter from `.claude/CLAUDE.md`, plus mypy and ruff, then make exactly one commit.

## WHERE

- `docs/hub/data-model.md`
- `docs/hub/architecture.md`
- `docs/hub/data-inventory/pr.md`
- `docs/hub/data-inventory/hub-memory-and-settings.md`
- `docs/hub/data-inventory/row-view.md`

## WHAT (edits)

- `data-model.md`:
  - **`RowMemory` table:** add `seen_active_open` (written by the engine after every full build for open `active` scope rows; reset by Dismiss / Clear) and `last_pr_number` (written by `pr_health`; never cleared).
  - **Issue → PR row:** a closed or merged PR is not listed, but the last open PR number is remembered in `RowMemory.last_pr_number` and shown for merged rows.
  - **"merged from label only":** replace with: label `merged`, or a kept row with a remembered PR → `#<pr> · merged`; without a remembered number → `merged`.
  - **Scopes:** every scope also gets the `kept_merged` selector (closed issues this run saw open and active, merged, not dismissed). Kept rows are context rows: greyed in every mode, `Attention.NONE`, ranked last.
  - **The `merged` row / PR cell text:** as above. Add the limitation: an issue closed by hand after its PR closed unmerged, or one resolved to another PR by mention, can show `#<pr> · merged`.
  - **`dimmed` row (~l.365):** add that kept rows are greyed in every mode (`colours`, `active`, `next`), on top of the highlight rule.
  - **`priority` row (~l.362):** the rank runs 1–6: kept rows get rank 6 and sort last.
  - **Footer list:** add `kept_merged` 32 to the left zone.
  - **Actions / menu:** add Dismiss merged/closed issue (row) and View → Clear merged rows (global); nothing persists across restarts and there is no timer.
- `architecture.md`:
  - the `RowMemory` contents list (line ~71): add the seen-active marker and the last PR number;
  - the row-selectors text (line ~72) and table (line ~87): add `kept_merged` (every scope);
  - the view-modes line (~l.73, "Colours = none dimmed / Active = context rows dimmed / …"): add that kept rows are greyed in every mode and ranked last (rank 6).
- `data-inventory/row-view.md`:
  - the `context` row (~l.17, "dimmed only under highlight Active"): kept rows (closed, picked only by `kept_merged`) are greyed in every mode and ranked last (rank 6);
  - the `dimmed` row (~l.30, highlight-stage rule): add that kept rows are greyed in every mode.
- `data-inventory/pr.md`: revise the "merged from label only, no number" bullet and the "Closed (not needed): last PR number in `RowMemory`" entry. The number is now kept, from `pr_health` and not from GitHub.
- `data-inventory/hub-memory-and-settings.md`:
  - revise "Closed (not needed): `last_pr` in `RowMemory`";
  - add table rows for `RowMemory.seen_active_open` and `RowMemory.last_pr_number`.

## HOW

Keep each edit to the sentence or table row it changes. Say what the hub does, not which issue changed it.

## Checks

- Search the five files for any statement that contradicts the code (`search_files` for "merged", "last_pr", "RowMemory", "dimmed", "rank" and the view-modes wording "highlight" / "greyed").
- Full unit test run once; fix only what fails.
