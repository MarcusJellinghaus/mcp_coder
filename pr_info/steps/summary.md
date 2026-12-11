# Summary — #1755 `merge-pr --repo <section or owner/repo>`

## Goal

`mcp-coder gh-tool merge-pr <N> --repo <value>` merges a PR of another repo **without a local
checkout**. `<value>` is a `[coordinator.repos.<name>]` section name of the user `config.toml`
or an `owner/repo` (matched case-insensitively against each section's `repo_url`). `/epic_run`
uses it, through `epic-run-operator`, for sibling-repo children at `status-10`. Repos without
a coordinator section keep the ready-to-merge stop.

## Architectural / design changes

- **Checkout-free `merge-pr`.** The gate and merge helpers (`check_ci_on_sha`,
  `run_alert_gate`, `_poll_mergeable_state`, `pr_head_sha`, `squash_merge`) already take
  `target: Target` (`Path | str`, `workflow_utils/github_target.py`). `merge_pr.py` now
  threads a `Target` through `_find_pr` / `_decide` and builds its `PullRequestManager`
  from `manager_kwargs(target)`. No change to the gates or the stdout tokens.
- **PR lookup by target kind.** One `isinstance(target, Path)` branch in `_find_pr`:
  - `Path` (checkout): branch names from `list_remote_branches` — unchanged, ls-remote
    failure stays exit 2.
  - `str` (repo URL): branch names from `list_pull_requests(state="open")` (`head_branch`).
  - Both: the same `(^|/)<N>[-_]` filter, then `find_pull_request_by_head(branch)`
    (keeps the same-owner filter), then the existing `no-pr` / `several-prs` logic.
  - With a URL, `list_pull_requests` catches every `GithubException` (404, 5xx, network,
    and also 401/403 auth and rate-limit errors) and returns `[]` → `refused: no-pr`,
    not exit 2.
- **Section lookup helper.** `utils/repo_config.py` gains one public function,
  `resolve_repo_url(value) -> str`. It reads `load_config()` only (no
  `validate_repo_config`). No match → `ValueError` whose message is the distinct line
  `No coordinator section matches --repo '<value>' (configured sections: a, b)`.
  The CLI can't use the hub's `RepoRegistry` (import-linter keeps `cli` / `hub` siblings).
- **Errors reuse the existing exit-2 path.** `execute_merge_pr` already logs a
  `ValueError`'s message as its last log line and returns 2. The unknown-repo error and
  the `--repo` + `--project-dir` conflict both raise `ValueError` inside that `try`. No
  argparse group, no change to `cli/shared_args.py`.
- **Hook.** `tools/hooks/epic_run_operator_allow.py` allows two more fixed Bash shapes
  (section form and `owner/repo` form), each with its own log name; `\1` is the issue
  number.
- **`/epic_run` log cleanup.** The operator reports the log path; the
  skill deletes the path it got. At the run's end it deletes only its own children's
  leftover logs (`merge_pr_<N>.log` local, `merge_pr_<owner>_<repo>_<N>.log` sibling), no
  `merge_pr_*` glob: `.scratch/` is shared with other sessions.
  Bookkeeping uses `owner/repo#N` for another repo's child (one rule in "Logs").
- **Regexes documented once** (`docs/repository-setup/agent-permissions.md`); the other
  permission docs describe the shape in words and link there.

## Exact strings (used across steps)

- Unknown-repo log message:
  `No coordinator section matches --repo '<value>' (configured sections: <a, b | none>)`.
  Logged with `logger.error`, so the log line carries a formatter prefix (`ERROR: ` or
  `<asctime> - <name> - ERROR - `); `/epic_run` matches
  `No coordinator section matches --repo` as a substring, not a prefix.
- Conflict: `--repo and --project-dir are mutually exclusive`
- Hook, section form:
  `mcp-coder gh-tool merge-pr <N> --repo <section> > .scratch/merge_pr_<section>_<N>.log 2>&1`
- Hook, `owner/repo` form:
  `mcp-coder gh-tool merge-pr <N> --repo <owner>/<repo> > .scratch/merge_pr_<owner>_<repo>_<N>.log 2>&1`
- Old install (argparse): `unrecognized arguments: --repo`

## Files

Modified:

- `src/mcp_coder/utils/repo_config.py` — `resolve_repo_url` (step 1)
- `tests/utils/test_repo_config.py` (step 1)
- `src/mcp_coder/cli/gh_parsers.py` — `--repo` on `merge-pr` (step 2)
- `src/mcp_coder/cli/commands/merge_pr.py` — `Target` threading, PR lookup, `--repo` (step 2)
- `tests/cli/commands/test_gh_tool_merge_pr.py` (step 2)
- `tools/hooks/epic_run_operator_allow.py` (step 3)
- `tests/tools/hooks/test_epic_run_operator_allow.py` (step 3)
- `.claude/agents/epic-run-operator.md` (step 4)
- `.claude/skills/epic_run/SKILL.md` (step 4)
- `docs/cli-reference.md`, `docs/configuration/config.md`,
  `docs/repository-setup/agent-permissions.md`, `docs/repository-setup/README.md`,
  `docs/repository-setup/claude-permissions/design-concept.md`,
  `docs/repository-setup/claude-permissions/tool-inventory.md`,
  `docs/repository-setup/github.md`, `.claude/CLAUDE.md` ("Privileged agents" line) (step 5)

Created: none (besides these plan files).

## Steps

1. `resolve_repo_url` helper in `utils/repo_config.py`.
2. `merge-pr --repo`: parser, `Target` threading, PR lookup through the API.
3. Hook: two `--repo` patterns.
4. `epic-run-operator.md` and `/epic_run` `SKILL.md`.
5. Docs.

## Out of scope

Changes to the merge gates; merging repos without a coordinator section; a reinstall step
after a sibling-repo merge; reference projects as a repo source.
