# Step 2 — unknown issue facts in `build_assessments`; the restart rules are tested in the assessment

## LLM prompt

> Read `pr_info/steps/summary.md` (section 1, "Unknown is decided in one place") and this file. Implement step 2 only, test first. Follow decisions 1, 2, 7 and 8 of issue #1995 and its constraints on `build_active_session_set`, rate limits and `is_session_stale`. Leave `session_restart.py` unchanged: it is slimmed in step 3. One commit with tests, implementation and passing checks.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/assessment.py`
- `src/mcp_coder/workflows/vscodeclaude/types.py`: the `unknown` field comment of `IssueState`
- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py`: the `unknown` field comment of `IssueFacts`
- `docs/hub/data-model.md`: G-10 and the "session issue facts" row
- `docs/hub/data-inventory/session.md`: the `issue_state` row

## WHAT

```python
def _known_issue(
    session: VSCodeClaudeSession,
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None,
    *,
    fetch_missing: bool,
) -> tuple[IssueData, dict[int, IssueData]] | None:
    """The session's issue and its repo's issues, or None when the facts are unknown."""

def _issue_facts(
    session: VSCodeClaudeSession,
    issue: IssueData,
    repo_issues: dict[int, IssueData],
    *,
    github_username: str | None,
    labels: LabelCatalogue,
) -> IssueFacts:
```

- `build_assessments` keeps its signature. In the loop:
  ```python
  found = _known_issue(session, cached_issues_by_repo, fetch_missing=fetch_missing)
  issue_facts = _UNKNOWN_FACTS if found is None else _issue_facts(session, *found, ...)
  ```
  The inline all-clear `IssueFacts(...)` block and the old three-way branch are removed.
- `_issue_facts` no longer fetches and has no `issue is None` paths:
  - `is_session_stale(session, cached_issues=repo_issues)` always gets a cache, so it never makes its live call
  - `stale_target = statuses[0] if statuses else None`
  - `no_status_label = not statuses`
- `_fetch_issue_individually` is unchanged. It still re-raises rate limits.
- `_github_username() if cached_issues_by_repo else None` is unchanged: no GET /user without a cache. `build_active_session_set` therefore still makes no GitHub call.

## ALGORITHM (`_known_issue`)

```
if not cache: return None                                   # None or {} → unknown, no fetch
repo_issues = cache.get(repo) or {}; issue = repo_issues.get(number)
if issue is None:
    if not fetch_missing: return None
    fetched = _fetch_issue_individually(repo, number)       # also when cache has no entry for repo
    if not fetched or number not in fetched: return None    # nothing written
    repo_issues = {**fetched, **repo_issues}; cache[repo] = repo_issues; issue = repo_issues[number]
if issue["number"] == 0 or issue["state"] not in ("open", "closed"): return None
return issue, repo_issues
```

`cache[repo]` is assigned a new dict, so an inner dict shared with another holder is never mutated.

## DATA

- Unknown → `_UNKNOWN_FACTS` → `decide` turns DELETE / RESTART / HOLD into SKIP `"issue facts unknown"`.
- After a successful single fetch, the caller's cache dict holds `cache[repo]` with the fetched issues. Entries already there win.

## Docstrings and comments to update (`assessment.py`)

- Module docstring.
- `build_assessments`: drop "READ-ONLY builder". It now says: no disk writes; with `fetch_missing=True` a singly fetched issue is merged into the caller's cache dict.
- `fetch_missing`: no cache, an empty cache, a failed or empty fetch, an empty issue or an unknown state give unknown facts, whatever `fetch_missing` is.
- `_issue_facts`, and the comment block in the loop: removed or replaced by the `_known_issue` docstring.

## Field comments to update (`types.py`, `assessment_layers.py`)

- The `unknown` field comment on `IssueState` and on `IssueFacts` currently reads `issue facts not available (fetch_missing=False)`. Change both to say that the issue could not be loaded (no or empty cache, failed or empty single fetch, empty issue, unknown state), on every path, not only with `fetch_missing=False`.

## Docs

- `data-model.md` G-10 and the "session issue facts" row: an issue that can't be loaded is unknown on every path (CLI and hub). Name the cases: no or empty cache, failed or empty single fetch, empty issue, unknown state. A single fetch happens only with `fetch_missing=True` and a non-empty cache, and it is merged into the cache.
- `session.md`, the `issue_state` row: add `no_status_label` and `unknown`. The source is the cache, or one fetch merged into it; a missing issue is unknown.

## TESTS

- `tests/workflows/vscodeclaude/test_assessment_unknown.py`: one parametrized test with `fetch_missing=True`, for a clean session that is inactive and confirmed (or `user_requested=True`). Each case asserts `issue_state.unknown`, a decision that is neither RESTART nor DELETE, and that `status.IssueManager` is not called (no live call):
  - cache `None`: no fetch
  - cache `{}`: no fetch
  - repo entry without the issue, fetch returns `None`: cache unchanged
  - non-empty cache with no entry for the session's repo (decision 7), fetch returns `None` or a dict without the issue: unknown facts, cache unchanged (no `cache[repo]` added)
  - fetch returns a dict without the issue: cache unchanged
  - cached issue with `number=0`: also with `fetch_missing=False`
  - cached issue with state `""` / `"unknown"`
- Same file, two merge tests:
  - a non-empty cache without the repo's entry and a fetch that finds the issue → known facts, and the fetched issues are now in `cache[repo]`
  - a repo entry that already holds issue 7 and a fetch that returns a different issue 7 plus the session's issue → the existing issue 7 is kept
- Same file: a rate limit raised by the single fetch propagates out of `build_assessments`. Check `test_rate_limit_reraise.py` first; if it already covers this, don't add it.
- New `tests/workflows/vscodeclaude/test_assessment_issue_rules.py`: the rules that restart checks today, as one parametrized table through `build_assessments` with a cache. Use the patches of `test_assessment_unknown.py`, a clean inactive session and `user_requested=True`. Take the labels and expectations from the cases in `test_session_restart_issue_status.py` and `test_session_restart_skip_reasons.py`:
  - closed → DELETE
  - status that needs no session (pr-created, bot stage) → DELETE
  - ignore label → DELETE
  - open native blocker (`blocked_by_open=1`) on an eligible status → HOLD
  - no status label → SKIP `"no status label"`
  - eligible status equal to the session's status → RESTART
- `tests/workflows/vscodeclaude/test_assessment_issue_facts.py`: `test_fallback_failure_leaves_facts_clear` becomes a test that a failed fallback gives unknown facts, through `build_assessments`. Adapt the tests that call `_issue_facts` to its new signature.
- `tests/workflows/vscodeclaude/test_assessment_orchestration.py`: give `test_user_requested_skips_the_time_guard` a cache with an eligible issue, so it still asserts RESTART.
- Other unit tests that call `build_assessments` without a cache, or with a failing fetch, and expect RESTART or DELETE: give them a cache with the issue, or expect the unknown SKIP when the test is about missing data. Tests that only read the verdict or the flip stay as they are.
- The same applies to tests that reach `build_assessments` indirectly, through `run_launch_cycle` or `collect_status`, with `build_cached_issues_by_repo` patched to return an empty cache: an empty cache now gives unknown assessments. Check and update in this step:
  - `tests/cli/commands/coordinator/test_vscodeclaude_cli.py`
  - `tests/workflows/vscodeclaude/test_active_set_invariant.py`
  - `tests/workflows/vscodeclaude/test_explain.py`
- Integration tests: none.
