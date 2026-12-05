# Step 2 — Extract `status_rows` / `StatusRow` from `display_status_table`

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 2** as described in `pr_info/steps/step_2.md`. Write `tests/workflows/vscodeclaude/test_status_rows.py` first, then extract the row rules. The table output must stay byte-identical: all existing `test_status_display*.py` tests must pass unchanged. Run all checks. One commit.

## Goal

The hub (H1a) and the CLI use the same pure function for which rows are listed and what each row's action is. `display_status_table` only renders.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/types.py`: `StatusRow`
- `src/mcp_coder/workflows/vscodeclaude/status.py`: `status_rows`, slimmer `display_status_table`
- `src/mcp_coder/workflows/vscodeclaude/__init__.py`: export `status_rows`, `StatusRow`
- `tests/workflows/vscodeclaude/test_status_rows.py`: new

## WHAT

```python
# types.py
StatusRowKind = Literal["create", "create_untrusted", "needs_branch", "awaiting_merge"]

class StatusRow(NamedTuple):
    """One status-table row: issue key, folder, action kind and display texts."""
    repo_full_name: str
    number: int
    folder: str | None                   # session folder path; None for no-session rows
    kind: SessionAction | StatusRowKind  # decided action for session rows
    status: str                          # Status column text
    git: str                             # Git column text ("-" without session)
    vscode: str                          # VSCode column text ("-" without session)
    action: str                          # Next Action column text

# status.py
def status_rows(
    sessions: list[VSCodeClaudeSession],
    assessments: dict[str, SessionAssessment],
    eligible_issues: list[tuple[str, IssueData]],
    issues_without_branch: set[tuple[str, int]],
    untrusted_keys: set[tuple[str, int]],
    to_be_deleted: set[str],
    *,
    repo_filter: str | None,
) -> list[StatusRow]
```

`display_status_table` keeps its signature (including the unused `cached_issues_by_repo`).

## HOW

The two loops of `display_status_table` move into `status_rows` as they are, including the skip rules, the debug line and the repo filter on the short name. The only change is that each loop appends a `StatusRow` instead of a list. `display_status_table` then does:

```python
to_be_deleted = load_to_be_deleted(workspace_base)
rows = status_rows(sessions, assessments, eligible_issues,
                   issues_without_branch or set(), untrusted_keys or set(),
                   to_be_deleted, repo_filter=repo_filter)
table = [[r.repo_full_name.split("/")[-1], f"#{r.number}", r.status,
          Path(r.folder).name if r.folder else "-", r.git, r.vscode, r.action] for r in rows]
# then today's print: tabulate(...) or "No sessions or eligible issues found."
```

`repo_full_name.split("/")[-1]` equals today's `repo_short` expression whether or not the name contains "/".

## ALGORITHM

```
for session: skip if folder name in to_be_deleted, no assessment, closed+inactive+missing (debug), or repo short != filter
    -> StatusRow(repo, n, folder, decision.action, status text, git_status, vscode text, action text); remember key
for repo, issue in eligible: skip if key in session keys or repo short != filter
    needs_branch -> ("needs_branch", "-> Needs branch"); not eligible status -> ("awaiting_merge", "(awaiting merge)")
    else create: key in untrusted_keys -> ("create_untrusted", "-> Create and start (untrusted body: review-only)") else ("create", "-> Create and start")
    -> StatusRow(repo, n, None, kind, status, "-", "-", action)
```

`.to_be_deleted` and trust behave as today: a soft-deleted session is dropped, so its eligible issue shows as "Create and start". It gets the untrusted mark only if its key is in `untrusted_keys`, which `find_untrusted_launch_keys` never adds for session issues.

## Tests (write first)

`test_status_rows.py`, using `make_assessment` / `make_session_at` from `tests/workflows/vscodeclaude/conftest.py`:

- A session row carries the issue key, the folder path, `kind == decision.action` and the display texts. A SKIP row has the action `"!! <reason>"`.
- A session whose folder is in `to_be_deleted` is not listed, and its eligible issue becomes a `create` row.
- A closed, inactive session with a missing folder is not listed. A live zombie is listed.
- No-session rows: `needs_branch`, `awaiting_merge`, `create`, `create_untrusted`, each with `folder is None` and `git == vscode == "-"`.
- `repo_filter` matches the short repo name for both loops.

## DATA

`list[StatusRow]`, in today's table order: session rows first, then eligible issues.
