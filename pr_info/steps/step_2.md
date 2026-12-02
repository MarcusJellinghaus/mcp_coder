# Step 2 — `mcp-coder gh-tool merge-pr` command

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md` (already implemented), then
> implement `pr_info/steps/step_2.md` only. Precondition: `src/mcp_coder/workflow_steps/merge.py`
> exports `check_ci_on_sha`, `pr_head_sha`, `run_alert_gate`, `squash_merge` and
> `AlertGateResult`; if it does not, write one line to `pr_info/.blocked.txt` and stop.
> Follow TDD: write `tests/cli/commands/test_gh_tool_merge_pr.py` and the `test_help.py` update
> first, then the module, the CLI wiring and `docs/cli-reference.md`. Run pylint, pytest (fast
> unit set, `-n auto`), mypy, lint-imports, tach, format and `check_file_size`; all must pass.
> One commit.

## WHERE

- `src/mcp_coder/cli/commands/merge_pr.py` — new.
- `src/mcp_coder/cli/gh_parsers.py` — `merge-pr` parser in `add_gh_tool_parsers` (after `set-status`).
- `src/mcp_coder/cli/command_catalog.py` — `COMMAND_DESCRIPTIONS["gh-tool merge-pr"]`; in `COMMAND_CATEGORIES` TOOLS, insert `"gh-tool merge-pr"` after `"gh-tool set-status"`.
- `src/mcp_coder/cli/main.py` — `_handle_gh_tool_command`: lazy import branch as `set-status` does; add `'merge-pr'` to the subcommand list in the error text.
- `docs/cli-reference.md` — table row after `gh-tool set-status` and a `### gh-tool merge-pr` section after `### gh-tool set-status`'s section.
- `tests/cli/commands/test_gh_tool_merge_pr.py` — new.
- `tests/cli/commands/test_help.py` — expected list, count 26 → 27, TOOLS order.

## WHAT (`merge_pr.py`)

```python
_READY_STATES = frozenset({"clean", "has_hooks"})

def _find_pr(project_dir: Path, issue_number: int) -> PullRequestData | str: ...
def _review_token(feedback: PRFeedback) -> str | None: ...
def _mergeable_token(state: str | None) -> str | None: ...
def _decide(project_dir: Path, issue_number: int) -> str: ...
def execute_merge_pr(args: argparse.Namespace) -> int: ...
```

## HOW

Imports (patched by the tests under `mcp_coder.cli.commands.merge_pr.<name>`):

```python
from ...mcp_workspace_git import list_remote_branches
from ...mcp_workspace_github import PRFeedback, PullRequestData, PullRequestManager
from ...workflow_steps.merge import check_ci_on_sha, pr_head_sha, run_alert_gate, squash_merge
from ...workflow_steps.rebase import _poll_mergeable_state
from ...workflow_utils.rate_limit import as_rate_limit
from ...workflows.utils import resolve_project_dir
```

- Works only through the GitHub API on the PR's head SHA; never reads local HEAD, never checks out.
- Every exit-2 condition **raises**; `execute_merge_pr`'s top-level handler returns 2. No custom exception class: rate limits are raised as the `GitHubRateLimitError` from `as_rate_limit`, other cases as `RuntimeError(<message>)`.
- `execute_merge_pr`, as the other gh-tool commands:
  ```python
  try:
      project_dir = resolve_project_dir(args.project_dir)
      line = _decide(project_dir, args.issue_number)
  except ValueError as e:            # bad --project-dir, no GitHub token
      logger.error("%s", e); return 2
  except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
      logger.error("Error during merge-pr: %s", e)
      logger.debug("Exception details:", exc_info=True); return 2
  print(line)
  return 0 if line.startswith("merged PR #") else 1
  ```
- Log a refusal's detail at WARNING where it adds information (e.g. `alerts-unavailable`: `gate.detail`; `merge-refused`: the merge `message`).

## ALGORITHM

```
_find_pr:  remote = list_remote_branches(pd); not success -> raise RuntimeError("git ls-remote failed: …")
           pattern = (^|/)N[-_];  prs = [pr for b in remote["branches"] if pattern.search(b)
                                      for pr in PullRequestManager(pd).find_pull_request_by_head(b) if pr["head_sha"]]
           0 -> "no-pr"; >1 -> "several-prs"; else prs[0]

_review_token(fb): for section in ("threads", "comments"): rl = as_rate_limit(exc) if present -> raise rl
           "threads" in fb["unavailable"] -> "review-read-failed"
           fb["unresolved_threads"] -> "threads"; fb["changes_requested"] -> "changes-requested"; else None

_mergeable_token(state): state = state or "unknown"; ready -> None; dirty/behind -> state; else f"not-mergeable:{state}"

_decide:   pr = _find_pr(...) (str -> refused);  pr["draft"] -> draft
           _review_token(PullRequestManager(pd).get_pr_feedback(pr["number"]))
           check_ci_on_sha(pd, branch, sha): failed -> ci-failed; soft -> ci-not-green
           gate = run_alert_gate(pd, number, sha): rate_limited -> raise RuntimeError; check_failed -> alerts-unavailable; alerts -> alerts
           _mergeable_token(_poll_mergeable_state(pd, branch)); _review_token(gate.feedback)
           pr_head_sha(pd, branch) != sha -> head-moved
           r = squash_merge(pd, pr, sha): merged -> f"merged PR #{n} into {base}"; 409 -> head-moved;
               429 -> raise RuntimeError; else f"merge-refused:{r['status'] or 'error'}"
```

`branch = pr["head_branch"]`, `sha = pr["head_sha"]`, `base = pr["base_branch"]`. Each refusal
returns `f"refused: {token}"`. The early `get_pr_feedback` call passes no `include_alerts`
keyword (see the comment in `merge.py`); its alert sections are ignored by `_review_token`.
`gate.feedback` is never `None` when the verdict is `clear` (assert it for mypy).

## DATA

- stdout line: `merged PR #<pr> into <base>` or `refused: <token>`.
- Exit codes: 0 merged, 1 refused, 2 error.
- Tokens: `no-pr`, `several-prs`, `draft`, `threads`, `changes-requested`, `review-read-failed`, `ci-failed`, `ci-not-green`, `alerts`, `alerts-unavailable`, `dirty`, `behind`, `not-mergeable:<state>`, `head-moved`, `merge-refused:<status>`.

## Parser (`gh_parsers.py`)

```python
merge_pr_parser = gh_tool_subparsers.add_parser(
    "merge-pr",
    help=COMMAND_DESCRIPTIONS["gh-tool merge-pr"],
    description="Squash-merge an issue's open PR through the GitHub API if no showstopper "
    "blocks it; otherwise refuse. Writes nothing else.",
    formatter_class=WideHelpFormatter,
    epilog="""Exit codes:
  0  Merged - "merged PR #N into <base>" printed to stdout
  1  Refused - "refused: <token>" printed to stdout
  2  Error (invalid project dir, no repository or GitHub token, auth error,
     rate limit, branch listing failed, unexpected exception)

Refusal tokens:
  no-pr, several-prs, draft, threads, changes-requested, review-read-failed,
  ci-failed, ci-not-green, alerts, alerts-unavailable, dirty, behind,
  not-mergeable:<state>, head-moved, merge-refused:<status>""",
)
merge_pr_parser.add_argument("issue_number", type=int, help="GitHub issue number")
add_project_dir_arg(merge_pr_parser)
```

Catalog description: `"Squash-merge an issue's PR if nothing blocks it"`.

## `docs/cli-reference.md`

- Table row: `` | [`gh-tool merge-pr`](#gh-tool-merge-pr) | Squash-merge an issue's PR if nothing blocks it | ``.
- Section `### gh-tool merge-pr` (between `---` separators like its neighbours):
  - one-line purpose (used by `/epic_run`);
  - `bash` synopsis `mcp-coder gh-tool merge-pr ISSUE_NUMBER [--project-dir PATH]`;
  - behaviour paragraph: finds the open PR whose head branch matches `N-…` / `…/N_…`; checks draft, unresolved review threads, standing changes-requested reviews, real-green CI on the head SHA (waits for pending CI), code-scanning alerts, mergeable state, review state again and the head SHA; squash-merges with the SHA guard. Independent of `auto_merge` and of the status label. Writes nothing else (no labels, comments, rebase or push). Result line on stdout, logs on stderr; exit 0 / 1 / 2;
  - the refusal tokens as a list with one short meaning each;
  - example `mcp-coder gh-tool merge-pr 123`.

## Tests (written first)

`tests/cli/commands/test_gh_tool_merge_pr.py`:

- Fixture patching in `mcp_coder.cli.commands.merge_pr`: `resolve_project_dir`, `list_remote_branches` (success, branches `["123-feature", "main"]`), `PullRequestManager` (one PR: number 7, title, `head_branch="123-feature"`, `head_sha=SHA`, `base_branch="main"`, `draft=False`; clean feedback), `check_ci_on_sha` → `"green"`, `run_alert_gate` → `AlertGateResult("clear", feedback=clean)`, `_poll_mergeable_state` → `"clean"`, `pr_head_sha` → `SHA`, `squash_merge` → merged result. Args via `argparse.Namespace(issue_number=123, project_dir=None)`.
- Happy path: exit 0, stdout `merged PR #7 into main`, `squash_merge` called with the PR and `SHA`.
- One parametrized table: (mutation, expected stdout, expected exit 1) per token: `no-pr` (no matching branch; also a match whose PR has `head_sha=None`), `several-prs` (two branches, one PR each), `draft`, `threads`, `changes-requested`, `review-read-failed`, `ci-failed`, `ci-not-green`, `alerts`, `alerts-unavailable`, `dirty`, `behind`, `not-mergeable:blocked`, `not-mergeable:unknown` (poll → `None`), second-read `threads` (only in `gate.feedback`), `head-moved` (re-check), `head-moved` (merge 409), `merge-refused:405`, `merge-refused:error` (status `None`).
- Exit 2 table: `resolve_project_dir` raises `ValueError`; `PullRequestManager` raises `ValueError` (no token); branch listing fails; `find_pull_request_by_head` raises `GithubException(401)`; rate limit in `unavailable["threads"]` and in `unavailable["comments"]`; gate verdict `rate_limited`; gate raises a rate limit; merge 429. Stdout empty for exit 2.
- Order checks: a draft PR never calls `check_ci_on_sha`; a `ci-failed` never calls `run_alert_gate`; any refusal never calls `squash_merge`.
- Regex: branch `feature/123_x` matches; `1234-x` and `x123-y` don't.
- `TestGhToolMergePrIntegration` (as `TestGhToolCheckoutIssueBranchIntegration`): `create_parser()` parses `gh-tool merge-pr 123` and `--project-dir`; the epilog contains `Exit codes:`, `0  Merged`, `1  Refused`, `2  Error`, `Refusal tokens:` and every token.

`tests/cli/commands/test_help.py`: add `"gh-tool merge-pr"` to the expected list and to the TOOLS order after `"gh-tool set-status"`; count 27.

`tests/docs/test_cli_reference.py` and `tests/cli/test_help_anti_drift.py` must pass unchanged.
