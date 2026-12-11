# Step 4 — `RowView.kind` and the PR-row builder `pr_rows.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_4.md`). Steps 1–3 are done. Write the tests first, then the code.
Run mypy, ruff and the pytest command below; all must pass. One commit. The builder is
not wired into `publish` yet (step 6).

## WHERE

- `src/mcp_coder/hub/core/model.py` (modify `RowView`)
- `src/mcp_coder/hub/core/pr_rows.py` (new)
- `tests/hub/core/test_pr_rows.py` (new)

## WHAT

```python
# model.py — RowView, after `busy` and before the compare=False render fields
kind: Literal["issue", "pr"] = "issue"

# pr_rows.py
PR_AUTHOR: CellKey[str] = CellKey("pr_author")          # login, "me" for the current user
FOR_ISSUES: CellKey[tuple[int, ...]] = CellKey("for_issues")
DRAFT_FLAG = PrFlag("draft", "draft pull request")
PR_NEXT_ACTIONS = ("resolve conflict", "fix CI", "merge", "review", "waiting for")

def pr_next_action(data: PrRowData, me: str | None) -> tuple[int, str]: ...
def build_pr_rows(
    part: OpenPrs | None,
    ctx: AssessContext,
    shown: Mapping[str, RepoRef],      # casefolded full name → ref (publish._shown_refs)
    stale: frozenset[str] = frozenset(),
) -> list[RowView]: ...
```

## HOW

- Imports: `PrCell`, `PrFlag`, `PR_CELL`, `health_flags`, `merge_ready` from
  `assess.pr_cell`; `ASSIGNEES`, `assignee_names`, `assignment_of` from `assess.status`;
  `OpenPrs`, `PrRowData` from `sources.pr_health`; `LOCAL_FAVOURITES` from
  `rows.favourites`; `local_favourite_keys` from `favourite_entries` (step 3). Nothing
  imports `publish` or `columns`.
- Favourites are decided here, from the current settings, on every publish:
  `fav = local_favourite_keys(ctx.settings, ctx.repos)`;
  `selected_by = data.selected_by + ((LOCAL_FAVOURITES,) if data.key in fav else ())`.
  A row whose `selected_by` is empty (a favourite candidate no longer favourited) is
  dropped. So Add / Remove favourite shows on the next re-publish, without a
  `pr_health` poll.
- Per `PrRowData` whose repo is in `shown` and whose `selected_by` is non-empty, build a
  `RowView`:
  - `key=data.key`, `repo_name=ref.name`, `title=data.title`, `url=data.url`,
    `kind="pr"`, `selected_by=selected_by`, `context=False`;
  - `status=None`, `category=None`, `held=False`, `hold_reasons=()`;
  - `assignment=assignment_of(list(data.assignees), ctx.me)`;
  - `rank, next_action = pr_next_action(data, ctx.me)`; `next_action=next_action`;
  - `attention`, `attention_reasons` from the attention rules below
    (`Attention.NONE`, `()` when none applies);
  - `why=(f"PR health: {data.error}",)` when `data.error`, else `()`;
  - `cells` with the cells below;
  - `inline_action=None`, `priority=(rank, number)`, `stale=stale`, `next_to_pick=False`,
    `dimmed=False`;
  - `busy=ctx.memory[key].busy` when a memory entry exists.
- Cells:
  - `PR_CELL`:
    - with health: `PrCell(number, url, branch=data.head_branch, head_sha, base_branch,
      draft=data.draft, flags=health_flags(health, ref.auto_merge) + [DRAFT_FLAG if draft],
      merge_ready=merge_ready(health, held=False))`;
    - without health: `PrCell(number, url, branch, draft, flags=(DRAFT_FLAG,) if draft else ())`.
  - `ASSIGNEES`: `assignee_names(list(data.assignees), ctx.me)`.
  - `PR_AUTHOR`: `"me"` when the author matches `ctx.me` (casefolded), else the author
    login, else `""`.
  - `FOR_ISSUES`: `data.for_issues`.
- Attention (sets `RowView.attention` / `attention_reasons`), the same texts as
  `assess/attention.py`:
  - `health.author_trusted is False` → `DARK_RED`, `untrusted PR author @<author>`;
  - `health.untrusted_logins` → `DARK_RED`, `untrusted PR feedback from @a, @b`.

## ALGORITHM (`pr_next_action`)

```
h = data.health
if h and h.merge_conflict:                 return 0, "resolve conflict"
if h and h.ci_failed:                      return 1, "fix CI"
if h and merge_ready(h, held=False):       return 2, "merge"
if not mine(data.author) and not (h and h.approved is True): return 3, "review"
return 4, f"waiting for @{data.author}"    # literal per the issue, also when the author is me
```

`build_pr_rows` returns the rows sorted by `priority` (= `(rank, PR number)`).

## DATA

`list[RowView]` with `kind="pr"`, finished later by publish.

## Tests (write first) — `tests/hub/core/test_pr_rows.py`

Build `AssessContext` with the helpers of `tests/hub/conftest.py`.

- Next Action precedence with one health per branch: conflict beats failing CI beats
  merge-ready beats review beats waiting. `review` when the author ≠ me and approved is
  not True; `waiting for @<author>` when approved or when the author is me; no health
  and author ≠ me → `review`.
- Built rows carry the text: `build_pr_rows(...)[i].next_action` is `"resolve conflict"`
  / `"fix CI"` / `"merge"` / `"review"` / `"waiting for @<author>"` for the matching
  health, not only `pr_next_action` on its own.
- Ordering: rows sorted by rank, then PR number.
- Favourites from settings: `selected_by=("unlinked_prs",)` with the key in
  `favourites.local` → `("unlinked_prs", "local_favourites")`; not in it →
  `("unlinked_prs",)`; `selected_by=()` with the key in `favourites.local` →
  `("local_favourites",)`; `selected_by=()` without it → no row.
- PR cell: `draft` flag only when `data.draft`; health flags present; `merge_ready` set.
- Attention: untrusted author → row `attention == DARK_RED` with its reason in
  `attention_reasons`; trusted and clean → `NONE`, `()`.
- Rows of repos missing from `shown` are skipped; `kind == "pr"`; `context is False`.
- `RowView` default `kind == "issue"` (existing rows unchanged).
- Cells: `ASSIGNEES` shows `me` for my login; `PR_AUTHOR`; `FOR_ISSUES`.
- An old-shaped `PrRowData` (empty title, fallback url) still builds a row.

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>], extra_args=["tests/hub/core/test_pr_rows.py", "tests/hub/core/test_publish_reuse.py"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
```
