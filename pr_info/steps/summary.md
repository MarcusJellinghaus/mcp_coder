# Summary — #1585 Hub: analysed-awaiting-blocker rows (F13)

Part of epic #1561 (step F13). Requirement: R-106 (part 2) — the hub shows issues
parked at `status-01b:analysed-awaiting-blocker` as "waiting on #N", and a chained
test proves the loop park → wait → re-analyse → approve.

## What already exists (reuse, no new code)

- **S1:** the `01b` label in `src/mcp_coder/config/labels.json`
  (`commands: ["/issue_analyse_supervisor"]`, `promotes_to` / `promotes_to_when_blocked`).
- **G6:** `issues_to_park` (`src/mcp_coder/workflows/coordinator/park.py`) parks a
  natively blocked `status-02` issue at `01b`; an ignore label never parks.
- **F5:** `HoldContributor` (order 150) — hold reasons and "held: …" why-lines;
  `build_work_groups` fills `ctx.links.open_blockers`; `links.resolve_ref`.
- **H1a:** `assess_row`, `CONTRIBUTORS`, `RowDraft`.
- **Reopen path:** when `blocked_by_open` drops to 0, vscodeclaude eligibility
  (`_filter_eligible_vscodeclaude_issues`) picks the issue up and `status_rows`
  gives "-> Create and start"; the session runs the label's `commands`.
- `priority.rank_of` already keeps held rows out of rank 1; `01b` has no `attention`.

## Architectural / design changes

One new **row contributor**, `AwaitingBlockerContributor`
(`name = "awaiting_blocker"`, `order = 320`), registered last in `CONTRIBUTORS`
(after `next_action` 300, which would otherwise overwrite Next Action, and after
`interactive_session` 310). It is pure (no I/O, no logging) and only acts on
`status-01b` rows, detected inline by `draft.status.internal_id ==
"analysed_awaiting_blocker"` — no new `parked` field on `StatusInfo` or `RowView`.

Rows it skips: context rows, rows whose `SESSIONS` fact has an error, rows with a
session (any `SessionPart` not `to_be_deleted`) — vscodeclaude's decision stands.

| Case | Condition | Writes |
|---|---|---|
| Held | `has_open_blocker(issue)` (`blocked_by_open > 0`) | `next_action` = "waiting on #N, #M, #O +K" (fallback "waiting on K blocker(s)") |
| Released | `blocked_by_open == 0` and no ignore label | one why-line by assignment: me → "blocker #N, #M closed — re-analysis" / "blocker released — re-analysis"; none → "assign to re-analyse"; other → nothing |
| Out | anything else (`None` count, ignore label only, …) | nothing |

Text rules:
- Ref text: `#N` when the blocker key's repo equals the row's repo (`facts.key[0]`),
  else `owner/repo#N`.
- Held: up to 3 keys from `ctx.links.open_blockers[facts.key]`;
  K = max(`blocked_by_open`, len(keys)) − shown; " +K" only when K > 0.
  No keys → literal "waiting on K blocker(s)" with K = `blocked_by_open`.
- Released (assigned to me): closed refs = `issue["blocked_by"]` refs resolved with
  `resolve_ref(ref, {}, ctx.repos)` whose state is not `"open"` (the context carries
  no issue map; refs are re-listed when the count changes). All closed refs are
  listed, no cap. No closed refs → "blocker released — re-analysis".
- Ignore-label check uses the raw labels (`ignore_reasons(labels, False,
  ctx.labels.ignore_labels)`), as `rank_of` and vscodeclaude eligibility do — not
  `draft.held`, which exempts an `Epic` label on a parent that eligibility still rejects.

No release log line, no notification, no change to Next Action on released rows
(`status_rows`' "-> Create and start" stays).

## Files

Created:
- `src/mcp_coder/hub/core/assess/awaiting_blocker.py`
- `tests/hub/core/assess/test_awaiting_blocker.py`
- `tests/hub/test_awaiting_blocker_loop.py`

Modified:
- `src/mcp_coder/hub/core/assess/__init__.py` (registration)
- `tests/hub/core/assess/test_next_action.py` (`test_contributor_spec`)
- `docs/hub/data-model.md` (§4.3, §4.10)
- `docs/hub/data-inventory/status-label.md` (drop `parked`)

## Steps

1. Contributor + registration + table tests + `test_contributor_spec` — `step_1.md`
2. Chained loop test — `step_2.md`
3. Docs — `step_3.md`

## Constraints

- Gap fixes only inside the files above; anything else → one line in
  `pr_info/.blocked.txt`.
- No helpers added to `tests/hub/conftest.py` (~719 lines); test helpers live in the
  new test files. Importing existing conftest helpers (`make_issue`, `make_context`,
  …) is fine.
- No new dependency, no pytest markers, no timing assertions, no live GitHub.
- Before each commit: `run_format_code`, then pylint, mypy, pytest
  (`-n auto`, fast unit marker set from CLAUDE.md).
