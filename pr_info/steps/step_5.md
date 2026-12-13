# Step 5 — `health_flags`: full flag set, draft, split review feedback, no auto-merge

Changes 2, 3, 4 and 8 of the issue. See `pr_info/steps/summary.md`,
section "4. One flag function for issue rows and PR rows".

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`).
> Implement only this step, test first: rewrite `health_flags` in
> `src/mcp_coder/hub/core/assess/pr_cell.py` to produce the full flag set
> with the gates below, drop its `auto_merge` parameter, move `DRAFT_FLAG`
> into `pr_cell.py`, add `CI running` to branch-only cells, and switch both
> callers (`PrCellContributor`, `pr_rows._pr_cell`). Keep the flag text
> `CI running` exactly (matched by `_waiting_why` in `next_action.py`). Run
> the project's checks for the changed modules and commit once.

## WHERE

- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/pr_rows.py`
- Tests: `tests/hub/core/assess/test_pr_cell.py`, `tests/hub/core/test_pr_rows.py`
  (and any other test asserting exact PR flag tuples that now gain
  `CI passed` / lose `auto-merge` / `review feedback`)

## WHAT

`pr_cell.py`:

```python
CI_FAILING = "CI failing"
CI_RUNNING = "CI running"
DRAFT_FLAG = PrFlag("draft", "draft pull request")

def health_flags(health: PrHealth) -> list[PrFlag]:
    """Return the flags of an open PR, in display order (issue rows and PR rows)."""
```

`_ci_failing` uses `CI_FAILING`. Remove the `auto-merge` flag.

Flag texts and sources (in this order):

| text | when | source (tooltip) |
|---|---|---|
| `merge conflict` | `merge_conflict` | `GitHub mergeable_state: dirty` (unchanged) |
| `CI failing` | `ci_failed` | `latest CI run: <conclusion>` (unchanged) |
| `CI running` | `ci_running` | `latest CI run not completed` (unchanged) |
| `CI passed` | `ci_status == "completed" and ci_conclusion == "success"` | `latest CI run: success` |
| `behind base` | `mergeable_state == "behind"`, not draft | `GitHub mergeable_state: behind — the head is out of date with the base` |
| `blocked` | `== "blocked"`, not draft, CI neither running nor failing | `branch protection: a required review or check is missing` |
| `unstable` | `== "unstable"`, not draft, CI neither running nor failing | `a non-required check is not passing` |
| `mergeability pending` | `== "unknown"` | `GitHub is still computing mergeability` |
| `draft` | `draft is True` | `draft pull request` (`DRAFT_FLAG`) |
| `code-scanning alerts` | as today | as today |
| `unresolved threads` | `trusted_threads` > 0 | `<n> trusted` |
| `changes requested` | `trusted_changes_requested` > 0 | `<n> trusted, newer than the last review round` |
| `comments` | `trusted_comments` > 0 | `<n> trusted, newer than the last review round` |
| `untrusted feedback`, `untrusted PR author`, `approved` | as today | as today |

The old combined `review feedback` flag is removed.

## HOW

- `PrCellContributor.contribute`, open-PR branch:
  `flags=tuple(health_flags(health) + label_flags)`.
- `PrCellContributor.contribute`, branch-only branch (`health.pr_number is None`):
  flags = `[_ci_failing(health)]` if `ci_failed`, plus
  `[PrFlag(CI_RUNNING, "latest CI run not completed")]` if `ci_running`, plus
  `label_flags`. No `CI passed` there. Update the module docstring sentence
  "Rows without a PR, without a failing CI run …" to "… without a failing or
  running CI run …".
- `pr_rows.py`: import `DRAFT_FLAG` and `health_flags` from `.assess.pr_cell`;
  remove `DRAFT_FLAG` from `pr_rows.__all__` and its definition.
  `_pr_cell(data, ref)`:
  - without health: `flags=(DRAFT_FLAG,) if data.draft else ()` (unchanged);
  - with health: `flags=tuple(health_flags(health))` (draft now comes from
    `health.draft`). `ref` is then unused in `_pr_cell` → drop the parameter
    and update the call in `_row`.
- `next_action.py` stays unchanged (`"CI running"` text kept).

## ALGORITHM

```
ci_busy = health.ci_running or health.ci_failed
not_draft = health.draft is not True
state = health.mergeable_state
append behind  if not_draft and state == "behind"
append blocked / unstable if not_draft and not ci_busy and state matches
append counts flags only when the count is a positive int
```

## DATA

`list[PrFlag]`; texts are stable (counts only in `source`), so the PR
column's filter values do not split per count.

## Tests (write first)

`test_pr_cell.py` (call `health_flags(health)` directly, plus contributor tests):
- one test per new flag with its source text;
- `blocked` and `unstable` absent while CI runs and while CI fails;
- `behind base` / `blocked` / `unstable` absent when `draft=True`;
- `draft` flag on an issue row whose PR is a draft;
- review split: counts `(3, 1, 2)` → three flags with `3 trusted` etc.;
  counts `(0, 0, 0)` → none of them;
- no `auto-merge` flag, `health_flags` takes one argument;
- branch-only cell: `CI running` shown; `CI passed` never shown; a
  branch-only row with CI running now gets a cell.

`test_pr_rows.py`:
- import `DRAFT_FLAG` from `mcp_coder.hub.core.assess.pr_cell`;
- PR row with a health whose `draft=True` shows `draft` once; without health
  `data.draft` still shows it;
- update expected flag tuples (e.g. `GREEN` now has `CI passed`).
