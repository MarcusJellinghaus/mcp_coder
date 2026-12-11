# Step 3 — `pr_health` collects PR rows → `OPEN_PRS` global fact

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_3.md`). Steps 1–2 are done. Write the tests first, then the code.
Run mypy, ruff and the pytest command below; all must pass. One commit.

Precondition: `PullRequestCache.open_prs()` exists (check with
`mcp__mcp-tools-py__get_library_source("mcp_workspace.github_operations.caching.pull_requests.PullRequestCache.open_prs")`).
If it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/sources/pr_health.py` (modify). If it would exceed ~600
  lines, move the pure helpers (`is_mine`, `branch_issue_numbers`, the dataclasses) to
  a new `src/mcp_coder/hub/core/sources/open_prs.py` and import them back.
- `src/mcp_coder/hub/core/favourite_entries.py` (new) — the stored `favourites.local`
  entries, with no hub dependencies at runtime: it imports neither `rows`, `assess`
  nor `sources` (only `Settings`, `RepoRegistry`, `IssueKey` under `if TYPE_CHECKING:`).
  - Move `LOCAL_FAVOURITES_KEY`, `parse_stored` and `clean_local_favourites` here from
    `rows/favourites.py` with `mcp__mcp-tools-py__move_symbol` (it updates the imports
    in `engine.py`, `tests/hub/conftest.py` and `tests/hub/core/rows/test_favourites.py`);
    no re-export is left in `rows.favourites`.
  - Add `local_favourite_keys(settings, repos) -> set[IssueKey]`: the canonical keys
    (`repos.canonical_key`) of the valid `favourites.local` entries of configured repos.
  - Why a separate module: importing `rows.favourites` runs `rows/__init__.py`, which
    loads `rows.merged` → `assess.next_action` → `assess/__init__.py` →
    `assess.attention` / `assess.pr_cell`, and both import `sources.pr_health` at module
    level. So `sources.pr_health` must never import the `rows` package.
- `src/mcp_coder/hub/core/rows/favourites.py` (import the moved names from
  `..favourite_entries`; `select_local_favourites` reuses `local_favourite_keys`)
- `src/mcp_coder/hub/core/sources/pr_health.py` imports `local_favourite_keys` from
  `..favourite_entries`, never from `..rows`. Step 4's `pr_rows` imports it from there too.
- `tests/hub/core/test_favourite_entries.py` (new): move the `LOCAL_FAVOURITES_KEY`,
  `parse_stored` and `clean_local_favourites` tests here from
  `tests/hub/core/rows/test_favourites.py`, and add the `local_favourite_keys` tests:
  - canonical spelling of a configured repo;
  - an unknown repo or a malformed entry is skipped;
  - casefolded duplicates give one key.
- `tests/hub/core/sources/test_pr_health_open_prs.py` (new)
- `tests/hub/core/sources/test_pr_health.py`: give `FakeCache` an `open_prs()` that
  returns `[]` by default, so the existing tests keep passing. Make no other changes:
  the file is 643 lines.

## WHAT

```python
UNLINKED_PRS = "unlinked_prs"          # selector name on PR rows

@dataclass(frozen=True)
class PrRowData:                       # one PR that gets its own row
    key: IssueKey                      # canonical (repo full name, PR number)
    title: str                         # pr.get("title") or ""
    url: str                           # pr.get("html_url") or f"{https_url}/pull/{n}"
    author: str | None
    assignees: tuple[str, ...]
    draft: bool
    head_branch: str
    selected_by: tuple[str, ...]       # (UNLINKED_PRS,) within the setting; () = favourite-only
                                       # candidate. LOCAL_FAVOURITES is never set here: publish
                                       # adds it from the current settings (step 4)
    for_issues: tuple[int, ...]        # sorted issue numbers of the `for #N` hint
    health: PrHealth | None
    error: str | None

@dataclass(frozen=True)
class OpenPrs:
    rows: tuple[PrRowData, ...]
    open_numbers: Mapping[str, frozenset[int]]   # casefolded full name → open PR numbers;
                                                 # only repos whose list was fetched OK

OPEN_PRS: PartKey[OpenPrs] = PartKey("open_prs")

def is_mine(pr: OpenPullRequest, me: str | None) -> bool
def branch_issue_numbers(branch: str) -> set[int]   # re.findall(r"(?:^|/)(\d+)[-_]", branch)

@dataclass(frozen=True)
class _Entry:            # existing; add:
    last_pr: int | None = None

@dataclass(frozen=True)
class _PrEntry:
    row: PrRowData
    next_due: datetime | None
    updated_at: str | None
    closing: tuple[int, ...]
```

`PrHealthSource` gets `self._pr_memory: dict[IssueKey, _PrEntry] = {}`.

## HOW

- `_remember` / `_failed` set `last_pr`:
  - fresh health with a `pr_number` → that number;
  - `lookup_error` ∩ `{"branch", "pr"}` and no number → previous entry's `last_pr`;
  - otherwise → `None`;
  - `_failed` keeps the previous `last_pr`.
- `poll` restructure:
  - Issue selection and the memory-served facts stay as today.
  - Then build the per-repo work list: the repos with due issues ∪ the shown repos
    that need the open-PR list.
  - A shown repo needs the list when the effective mode is not `none`, or it has a
    local-favourite entry that is not an open issue in `ctx.snapshot.issues`.
  - Effective mode: `unlinked_mode(ctx.settings)`, with `mine` and no `ME` treated as `none`.
  - `ME` comes from `ctx.snapshot.global_facts.get(ME)` (`sources.issue_cache.ME`).
  - Shown = `ctx.settings.get(f"repos.{ref.name}.show")`.
- `_assess_repo` becomes per repo:
  1. Load `PullRequestCache` (with `bypass_prs` as today), plus `BranchLookupCache` only
     when issues are due.
  2. Assess the due issues as today.
  3. If the repo needs the list, collect its PR rows (`_collect_prs`).
  4. Save the caches in `finally`: `pr_cache.save()`, then `branch_cache.save()` if loaded.
  5. A failing list fetch is isolated per repo: re-raise rate limits; otherwise keep that
     repo's previous `_pr_memory` rows with `error` set, and leave the repo out of
     `open_numbers`.
- Create one `PullRequestManager(repo_url=url)` per repo and use it for both the cache
  and `get_closing_issue_numbers`.
- Facts: the issue facts and memory updates as today, plus
  `global_facts={OPEN_PRS: Fact(OpenPrs(rows, open_numbers), now)}`.
- Prune `_pr_memory` to the keys of this run's rows, but keep the rows of repos whose
  list failed.

## ALGORITHM (`_collect_prs` for one repo)

```
in_rows = {self._memory[k].last_pr for selected issue keys k of this repo} - {None}
fav = local_favourite_keys(ctx.settings, ctx.repos) restricted to this repo
for pr in pr_cache.open_prs():            # numbers → open_numbers[repo]
    key = canonical_key(repo, n); sel = [UNLINKED_PRS] if mode=="all" or (mode=="mine" and is_mine(pr, me)) else []
    if n in in_rows or not (sel or key in fav): continue   # a favourite is only a candidate; selected_by = tuple(sel)
    health = memo if entry not due (next_due, GRACE as for issues) else assess_open_pr(pr, ...)  # per-PR try/except as issues
    closing = entry.closing if entry and entry.updated_at == pr["updated_at"] else pm.get_closing_issue_numbers(n)
    for_issues = sorted(N for N in branch_issue_numbers(head) | set(closing) if (repo, N) in snapshot.issues)
```

- `next_due` is `None` when `is_final(health)`, else `now + RECHECK`.
- A failed `assess_open_pr` keeps the previous health and sets `error`, next due after
  `RECHECK`.
- Read the `NotRequired` fields with `.get()` defaults: `title ""`, `html_url ""`,
  `assignees []`, `requested_reviewers []`.

## DATA

`SourceResult(facts=<issue facts>, memory=<last_pr_number updates>, global_facts={OPEN_PRS: Fact(OpenPrs, now)})`.
`OpenPrs.rows` is ordered by repo order, then PR number.

## Tests (write first) — `tests/hub/core/sources/test_pr_health_open_prs.py`

Build on the fakes of `test_pr_health.py`: `FakeCache.open_prs()` returns scripted PRs,
`assess_open_pr` and `get_closing_issue_numbers` are monkeypatched and counted.

- Inverse lookup: an issue fact with `pr_number=7` → PR 7 gets no row; PR 8 gets one.
- `last_pr`: the next run's issue health has `lookup_error=("pr",)` and no number → PR 7
  still gets no row.
- Mode `none`: no `open_prs` call for a repo without due issues and without favourites;
  no rows.
- Mode `mine`: rows only for PRs authored by, assigned to or review-requested from `ME`
  (casefolded); `ME` unknown → no rows and no list fetch.
- Mode `all`: every PR not in an issue row.
- A PR whose branch matches an issue (`1631-fix`, issue 1631 cached) but which is not
  that issue's PR gets a row with `for_issues == (1631,)` in every mode that selects it.
  With mode `none` it gets no row.
- Closing refs: `[42]` with issue 42 cached → `(42,)`; an uncached number is dropped; two
  branch numbers → both; no match → `()`.
- Closing refs are memoised: same `updated_at` → no second call; a changed `updated_at`
  → re-fetched.
- Favourite PR outside the setting (mode `none`): it is collected as a candidate with
  `selected_by == ()`; inside the setting it has `selected_by == ("unlinked_prs",)`.
  `"local_favourites"` never appears in `PrRowData.selected_by`.
- `open_numbers` holds all open PR numbers of a fetched repo; a repo whose fetch failed
  is missing.
- A non-final PR health is re-assessed only after `RECHECK`; a final one is re-assessed
  every run.
- A rate limit in `open_prs` propagates and the cache is saved first.
- An old-shaped PR without `title` / `html_url` → `title ""` and
  `url == "https://github.com/owner/repo/pull/<n>"`.
- Import order: the test module imports `mcp_coder.hub.core.sources.pr_health` before
  anything from `rows` or `assess` (keep that import first in the file), so a cycle
  through the `rows` package fails the test run.

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>], extra_args=["tests/hub/core/sources/test_pr_health_open_prs.py", "tests/hub/core/sources/test_pr_health.py", "tests/hub/core/sources/test_pr_health_settings.py", "tests/hub/core/rows/test_favourites.py", "tests/hub/core/test_favourite_entries.py", "tests/hub/core/test_engine_local_favourites.py"])
mcp__mcp-tools-py__run_lint_imports_check
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
```
