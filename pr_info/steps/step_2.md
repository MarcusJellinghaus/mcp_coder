# Step 2 — `merge-pr --repo`: checkout-free merge

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 (`resolve_repo_url`) is done. TDD: update and add the tests first, then the code.
Run mypy, ruff and the targeted pytest (`tests/cli/commands/test_gh_tool_merge_pr.py`,
unit marker filter from CLAUDE.md). One commit.

Precondition: `PullRequestManager.list_pull_requests(state=...)` exists in the installed
mcp-workspace (`get_library_source("mcp_workspace.github_operations.pr_manager.PullRequestManager.list_pull_requests")`).
If it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/cli/gh_parsers.py` — `merge-pr` parser
- `src/mcp_coder/cli/commands/merge_pr.py`
- `tests/cli/commands/test_gh_tool_merge_pr.py`

## WHAT

```python
def _find_pr(target: Target, issue_number: int) -> PullRequestData | str: ...
def _decide(target: Target, issue_number: int) -> str: ...   # param renamed only
def execute_merge_pr(args: argparse.Namespace) -> int: ...   # reads args.repo
```

Parser:

```python
merge_pr_parser.add_argument(
    "--repo", type=str, default=None, metavar="REPO",
    help="Coordinator section name or owner/repo from the user config.toml: merge that "
         "repo's PR without a local checkout. Not with --project-dir",
)
```

Epilog exit-2 line becomes: `2  Error (invalid project dir, unknown --repo, --repo with
--project-dir, no repository or GitHub token, auth error, rate limit, branch listing failed
(checkout only), unexpected exception)`, followed by one line: `With --repo, a GitHub error
in the PR lookup (incl. auth, rate limit) refuses no-pr.` Keep "Exit codes:", "0  Merged", "1  Refused",
"2  Error" and all refusal tokens (asserted by `test_epilog_documents_contract`).

## HOW

- Imports in `merge_pr.py`: `from ...utils.repo_config import resolve_repo_url`,
  `from ...workflow_utils.github_target import Target, manager_kwargs`.
- `_decide`: replace `project_dir` with `target` everywhere; the early feedback read uses
  `PullRequestManager(**manager_kwargs(target))`.
- `execute_merge_pr`, inside the existing `try` (the `except ValueError` branch logs the
  message and returns 2 — that is the unknown-repo log line):

```python
if args.repo and args.project_dir:
    raise ValueError("--repo and --project-dir are mutually exclusive")
target: Target = (
    resolve_repo_url(args.repo) if args.repo else resolve_project_dir(args.project_dir)
)
line = _decide(target, args.issue_number)
```

- Update docstrings: module docstring (works on a checkout or, with `--repo`, without one),
  `execute_merge_pr` exit-2 list.

## ALGORITHM (`_find_pr`)

```
if isinstance(target, Path):
    remote = list_remote_branches(target); fail -> RuntimeError; names = remote["branches"]
    manager = None
else:
    manager = PullRequestManager(**manager_kwargs(target))
    names = [pr["head_branch"] for pr in manager.list_pull_requests(state="open")]
    # list_pull_requests catches every GithubException (incl. 401/403, rate limit) -> [] -> "no-pr"
branches = list(dict.fromkeys(n for n in names if pattern.search(n)))   # dedupe, keep order
no branches -> "no-pr"
if manager is None: manager = PullRequestManager(**manager_kwargs(target))   # checkout: built only after a branch matched, as today
prs = [pr for b in branches for pr in manager.find_pull_request_by_head(b) if pr["head_sha"]]
none -> "no-pr"; >1 -> "several-prs"; else prs[0]
```

## DATA

Unchanged: stdout `merged PR #<n> into <base>` (exit 0) / `refused: <token>` (exit 1); exit 2
with nothing on stdout.

## Tests

- Existing: add `repo=None` to `_args()` and to the `Namespace` in `test_main_dispatches`;
  all existing tests keep passing unchanged otherwise.
- Fixture: patch `f"{_MODULE}.resolve_repo_url"` (return `"https://github.com/o/r"`) and set
  `pr_manager.list_pull_requests.return_value = [_pr(head_branch="123-feature"), _pr(head_branch="main", number=1)]`.
- New, with `Namespace(issue_number=123, project_dir=None, repo="o/r")`:
  - happy path: exit 0; `resolve_project_dir` and `list_remote_branches` not called;
    `resolve_repo_url` called with `"o/r"`; `PullRequestManager` called with
    `repo_url="https://github.com/o/r"`; `check_ci_on_sha`, `run_alert_gate`,
    `_poll_mergeable_state`, `pr_head_sha`, `squash_merge` get the URL string as target;
    `list_pull_requests` called with `state="open"`.
  - no matching open PR (`list_pull_requests` returns `[]`, e.g. after any API error incl.
    auth or rate limit) → `refused: no-pr`.
  - fork PR: branch matches but `find_pull_request_by_head` returns `[]` → `refused: no-pr`.
  - two matching branches (`123-a`, `fix/123_b`) → `refused: several-prs`.
  - duplicate head branch names in the list → `find_pull_request_by_head` called once.
  - unknown repo: `resolve_repo_url` raises `ValueError("No coordinator section matches --repo 'x' (configured sections: a)")`
    → exit 2, empty stdout, that message is the last ERROR record (`caplog`).
  - `repo="o/r"` and `project_dir="/p"` → exit 2, empty stdout, neither resolver called.
- Parser: `merge-pr 5 --repo mcp_coder` → `args.repo == "mcp_coder"`; default `args.repo is None`.
- Do not duplicate the refusal / error matrix for `--repo`: the gates are shared.
