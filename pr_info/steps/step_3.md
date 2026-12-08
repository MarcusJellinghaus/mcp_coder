# Step 3 — Docs: drop `parked`, describe the `awaiting_blocker` contributor

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`)
> exactly. Docs only; no code or tests change. Run `run_format_code` and pytest
> (`-n auto`, fast unit marker set from CLAUDE.md) to confirm nothing broke. One commit.

## Precondition

`docs/hub/data-model.md` §4.3 has a `parked` row and §4.10's `next_action` row
mentions "parked → \"waiting on #N\" (F13)"; `docs/hub/data-inventory/status-label.md`
has a `parked` row and the summary line "25 rows. Status: 13 exists as-is, 4 exists
/ needs change, 8 missing. Relevance: 18 must". If any of these differ, write one
line to `pr_info/.blocked.txt` and stop.

## WHERE

- `docs/hub/data-model.md` (§4.3, §4.10)
- `docs/hub/data-inventory/status-label.md`

## WHAT

### `data-model.md` §4.3 (Resolution table)

Remove the `parked` row. Below the table add one sentence:
"`status-01b` has no field of its own: the `awaiting_blocker` contributor (order 320,
F13) checks `internal_id == \"analysed_awaiting_blocker\"` inline (R-106)."

### `data-model.md` §4.10 (`next_action`, `why`, `inline_action` row)

Replace "parked → \"waiting on #N\" (F13)" with:
"`status-01b` rows without a session and with an open native blocker → \"waiting on
#N, #M, #O +K\" (up to 3 `open_blockers`, `owner/repo#N` for other repos; \"waiting on
K blocker(s)\" without open refs; F13). Released `01b` rows (`blocked_by_open == 0`, no
ignore label) keep `status_rows`' action and add a why-line: assigned to me \"blocker
#N closed — re-analysis\" (\"blocker released — re-analysis\" without refs), unassigned
\"assign to re-analyse\"".

### `data-inventory/status-label.md`

- Delete the `parked` table row (last row).
- In the `status-01b:analysed-awaiting-blocker` row, "Hub use" column: change
  "`parked`, \"waiting on #N\" (R-106, F13)" to "\"waiting on #N\" (R-106, F13)".
- Summary line: "25 rows" → "24 rows", "8 missing" → "7 missing", "18 must" → "17 must".
- Leave every other cell (including the `01b` row's status) unchanged.

## HOW / ALGORITHM

Text edits with `edit_file`; no pseudocode.

## DATA

None.

## Commit

`docs(hub): drop parked field, describe status-01b rows`
