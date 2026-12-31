# Step 2: read linked issues with `find_issue`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`, then implement step 2 only,
> tests first.
>
> Precondition: `IssueManager.find_issue` exists in the installed `mcp_workspace` (check with
> the library source or search tool). If it does not, write one line to
> `pr_info/.blocked.txt` and stop.

## WHERE

- `tests/workflows/analyse_issue/test_linked_issues.py`
- `src/mcp_coder/workflows/analyse_issue/steps.py`
- `docs/processes-prompts/processes/11-automated-issue-analysis.md`

## WHAT

Signature unchanged:

```python
def read_linked_issues(run: RunContext, issue: IssueData) -> LinkedIssues
```

`manager.find_issue(number: int) -> IssueData | None` replaces `get_issue_or_raise` in this
function only.

## HOW

- `IssueManager` is already imported through `mcp_coder.mcp_workspace_github`; no new import.
- Look up `find_issue = manager.find_issue` once, before the loop and outside every `try`.
  An outdated mcp-workspace must fail with `AttributeError`; the broad `except` in the loop
  would otherwise list every linked issue as unreadable.
- Handle `None` explicitly, even though the broad `except` would give the same result.
- The pull request check stays: `find_issue` accepts pull request numbers.
- Docstrings: `_is_pull_request` names `find_issue`; `read_linked_issues` and
  `LinkedIssues.unreadable` mention missing issues.

## ALGORITHM

```
find_issue = manager.find_issue
for number in the first MAX_LINKED_ISSUES candidates:
    try: linked = find_issue(number)
         reject if linked is None, is a pull request, or body trust is not TRUSTED
    except Exception: reject
    rejected -> unreadable; otherwise append "#N title\nbody" to texts
```

## DATA

`LinkedIssues` is unchanged. A missing issue goes to `unreadable`.

## TESTS

In `test_linked_issues.py`:

- Switch every `get_issue_or_raise` to `find_issue`, including the `assert_not_called` in
  `test_cross_repo_parent_skipped`. Widen the `_linked_reader` type to allow `None`.
- New: `find_issue` returns `None` -> number in `unreadable`, `texts` empty, no log record
  at WARNING or above (`caplog`).
- New, parametrized: the trust check returns `LOOKUP_FAILED`, and the trust check raises ->
  number in `unreadable`, `texts` empty.
- New: comments of linked issues are never read. Assert on all manager calls, not on one
  comment method:
  `{c[0] for c in manager.method_calls} == {"list_dependencies", "find_issue"}`.

The `get_issue_or_raise` uses in `test_steps.py` belong to `claim_issue` and stay.

Slow or integration tests: none.

## Docs

In `11-automated-issue-analysis.md`:

- "How a run works", item 2: a reference to a missing issue is not read either; the summary
  lists it with the linked issues that could not be read, and it does not mark the build
  UNSTABLE.
- "Limits and side effects", **mcp-workspace version**: the command needs an mcp-workspace
  with `find_issue` (release 0.1.14 does not have it); an older one fails with
  `AttributeError`.
