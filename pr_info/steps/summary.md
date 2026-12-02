# Summary: jenkins_watch — a merged PR ends a status-10 list entry with done (#1533)

## Goal

In list mode (`tools/jenkins_watch.py --issues`), a `status-10` entry never times
out. Today it ends only when the issue closes or gets the merged label. A human merge
into a non-default base, or a PR without `Closes #N`, leaves the watch waiting forever.

After this change, every repo read also checks the PR of each entry at a
`bots_follow_up` label (`status-10:pr-created`):

| PR state | Result line |
|---|---|
| Remembered PR merged | `RESULT: done <entry> merged #<pr> into <base>` |
| Remembered PR closed unmerged | `RESULT: your-turn <entry> status-10:pr-created (PR #<n> closed)` |
| No open PR on two reads ≥ 60 s apart | `RESULT: your-turn <entry> status-10:pr-created (no open PR)` |
| `ambiguous` lookup on two reads ≥ 60 s apart | `RESULT: your-turn <entry> status-10:pr-created (PR lookup ambiguous)` |
| PR read fails (not a rate limit) | `<entry> PR check failed: <error>` once; `<entry> PR check works again` on recovery; retried every read |
| Rate limit | the whole repo read fails (existing `GitHub check failed` path) |

`--issue N` is unchanged. `/epic_run` handles the new results.

## Architectural / design changes

- **New helper module `tools/jenkins_watch_prs.py`** — the whole PR check. It never
  imports `jenkins_watch` or `jenkins_watch_issues`; entries reach it through a small
  `Protocol` (`name`, `issue`, `pr`), so there is no import cycle.
  - `PrState` (dataclass): the per-entry run state — remembered PR number and head
    branch, one pending `(kind, first_seen)` pair, the stored verdict and a
    failing flag.
  - `check_prs(url, entries, reads, labels, now) -> list[str]`: called once per repo
    read. It clears stale state, resolves or re-checks each follow-up entry's PR,
    stores verdicts on `entry.pr`, and returns the `PR check failed / works again`
    lines.
  - `pr_decision(labels, status, decision, state)`: the priority rule. A stored
    verdict replaces `decide()`'s result only where `decide()` keeps watching on a
    `bots_follow_up` label. `closed`, ignore labels and the merged label win.
  - PR route = the coordinator's route (as `pr_health`):
    `BranchLookupCache.lookup(issue)` → `PullRequestCache.find_pr(branch)`. Both caches
    are loaded fresh per read and saved in `finally`. Once a PR is remembered,
    `find_pr(<remembered branch>)` is called directly. If that PR is no longer in the
    open-PR snapshot, `PullRequestManager.get_pull_request` reads it once.
  - Wrong-PR guard: the head branch must match `(^|/)<N>[-_]`. Otherwise it counts as
    "no open PR".
  - 60 s rule: constant `FOLLOW_UP_SECONDS = 60`, commented with mcp-workspace's
    `DUPLICATE_PROTECTION_SECONDS`. One pending pair covers both "no open PR" and
    "ambiguous", so a read with another kind or an open PR clears or replaces the
    time. A failed read leaves it alone.
- **`Entry`** (`tools/jenkins_watch_issues.py`) gains one defaulted field
  `pr: PrState`.
- **`Repo`** gains a defaulted last field
  `prs: Callable[[list[Entry], dict[int, IssueRead | None], Labels, float], list[str]] | None = None`.
  `_repo()` sets it to `functools.partial(check_prs, url)`, the same pattern as
  `Repo.read`. `single_repo` (`--issue`) leaves it `None`.
- **`jenkins_watch.py`**: `read_repo` calls `repo.prs(...)` inside its existing `try`,
  so a rate limit takes the `GitHub check failed` path. It passes the entries that are
  neither skipped (their own build runs) nor missing, then prints the returned lines.
  `check_labels` wraps `decide(...)` in `pr_decision`. The docstring is edited in
  place.
- **Line budget**: `tools/jenkins_watch.py` is at CI's 750-line hard limit. Step 1
  moves `Options`, `describe` and `list_line` to `tools/jenkins_watch_output.py`
  (about 35 lines freed); `jenkins_watch.py` imports them by name, so tests and
  callers are unchanged.
- **`/epic_run`**: new result rows, a `status-99:merged` write for an issue still open
  after a confirmed merge, and an open `status-99:merged` sub-issue counts as
  finished. The "say continue after merging into a non-default base" step and its
  `TaskStop` rule go away.

## Files

Created:
- `tools/jenkins_watch_prs.py` — PR check helper (step 2)
- `tests/tools/test_jenkins_watch_prs.py` — helper tests (step 2) and watch-level tests (step 3)

Modified:
- `tools/jenkins_watch_output.py` — receives `Options`, `describe`, `list_line` (step 1)
- `tools/jenkins_watch.py` — imports moved symbols (step 1); PR-check hook, `pr_decision`, docstring (step 3)
- `tools/jenkins_watch_issues.py` — `Entry.pr`, `Repo.prs`, `_repo()` wiring (step 3)
- `tests/tools/test_jenkins_watch_issues.py` — `_repo` sets `prs` (step 3)
- `docs/repository-setup/internal.md` — watcher row (step 3)
- `.claude/skills/epic_run/watch_list_mode.md` — new result rows (step 4)
- `.claude/skills/epic_run/SKILL.md` — merge stop, `TaskStop` rule, writes, finished rule (step 4)

## Steps

1. Free lines in `jenkins_watch.py`: move `Options` / `describe` / `list_line` (refactor).
2. Helper `tools/jenkins_watch_prs.py` with its unit tests (TDD).
3. Connect the helper to list mode (`Entry`, `Repo`, `read_repo`, `check_labels`, docstring, internal.md) with watch-level tests.
4. `/epic_run` skill text.

## Constraints to keep in mind (all steps)

- `tools/jenkins_watch.py` ≤ 750 lines (`check_file_size(max_lines=750)`).
- `mypy --strict` covers `tools/` → full type hints in the helper and its tests.
- Helpers never import `jenkins_watch`. Imports from `mcp_coder` go through the shims
  (`mcp_coder.mcp_workspace_github`, `mcp_coder.workflow_utils.rate_limit`), never
  `mcp_workspace` directly.
- `tests/tools/test_jenkins_watch_list.py` is over 600 lines → no new tests there.
- `.claude/` text must pass `tests/cli/commands/test_init_deployed_neutral.py` and
  `tests/cli/commands/test_init_deployed_paths.py`: no `.py` names or Python terms;
  repo-specific paths say "in the mcp-coder repository".
