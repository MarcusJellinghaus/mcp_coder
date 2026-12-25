# Summary — #2009: `/epic_run` works on the epic branch and offers the final PR; simpler handling of small findings

Text-only change: skill, agent and doc files. No Python code, no new tool grants, no new tests.

## Design changes

### `/epic_run` (`.claude/skills/epic_run/`)

1. **Run branch** — one new term, defined once in `SKILL.md`:
   - Epic mode: the shared `### Base Branch` of the run's open sub-issues in this repository
     (none open, e.g. on a resume → all of them, closed ones included). Read from trusted
     bodies only; a missing section or an untrusted body counts as `main`. All the same and
     not `main` → that branch; otherwise `main`.
   - List mode: always `main` (list mode keeps today's behaviour).
   - Every rule that named `main` as the place to return to, delete issue branches from,
     start / re-arm the watcher from, start lanes or launch `issue-approver` from now names
     the run branch. "Updating the base branch" updates the run branch.
   - New Start step (before the watcher): work out the run branch; if it is not `main`,
     switch to it with update through `epic-run-operator`.
   - Cleanup (at End and when the user stops the run): switch back to `main`.
   - "Issues with a non-default base" (#1997) stays, rescoped per bullet: the local-update,
     analysis-round (`origin/<base>`) and End handling applies when an issue's base differs
     from the run branch (mixed bases, other repos, list mode); the close-after-merge
     handling ("Close after the merge", "Merged but still open") applies to any base other
     than `main`, the epic branch included.
   - "This repo" = the checkout's git remote: members are the epic's linked sub-issues in this
     repo plus `## Children in other repos` refs naming it, also when the epic is in another
     repo.
2. **Final PR** — at End, when the run branch is not `main` and no sub-issue is held:
   offer it. Yes → follow the `rebase` skill with base `main` (it already runs the checks
   and force-pushes), then `github_pr_create(base="main", head=<run branch>)` with
   `Closes #<epic>` plus this repo's still-open sub-issues. Never merged by the run.
   Other repos: one line each.
3. **Merge value** — the `run.toml` write rule says `merge = true` / `merge = false`.
   Config `epic_run.merge`, journal lines and the `status.md` header keep `on` / `off`.

### `issue_analyse_supervisor` and `issue-analyst`

4. **All cases of one kind at once** — every round's brief asks the analyst to list every
   case of the same kind for each error it finds; the analyst agent has the same rule.
   No round is started for this (step 6's trigger list is closed and stays unchanged).
5. **Three levels for adjacent findings** — tiny → left out; small but easy to miss → one
   line in the issue, what is wrong, not how to fix it, no question; big or several
   sensible outcomes → asked as today. A small line is not a scope change (step 6).
   In-scope triage is unchanged.

### Decision taken (default, recommended in the discussion)

- Multi-repo epic: when the run has members in other repos, this repo's final PR does not
  name the epic (only this repo's open sub-issues); the run tells the user that the last
  final PR names it. Follows `docs/repository-setup/github.md`, "Epic Branches", step 5.
- Small findings get no new heading: the line goes next to the text it concerns.

## Files modified

| File | Steps |
|---|---|
| `.claude/skills/epic_run/SKILL.md` | 1, 2, 3 |
| `.claude/skills/epic_run/watch_list_mode.md` | 1 |
| `docs/repository-setup/github.md` | 2 |
| `.claude/skills/issue_analyse_supervisor/SKILL.md` | 4, 5 |
| `.claude/agents/issue-analyst.md` | 4 |

No files or folders are created (besides these plan files). Frontmatter (`allowed-tools`,
`tools`, hooks) is not touched: `tests/icoder/test_repo_skills.py` (`test_epic_run_grants`
forbids a `git rebase` grant) and `tests/icoder/test_repo_agents.py` must stay green.

## Steps

1. `/epic_run` run branch
2. `/epic_run` final PR (+ `github.md` step 4)
3. `/epic_run` merge value in `run.toml`
4. Analysis: all cases of the same kind
5. Analysis: three levels for adjacent findings
