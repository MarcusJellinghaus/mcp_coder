# review-plan review log 1

## Round 1 — 2026-12-11

**Findings**:

`pr_info/steps/step_4.md:40` — high — The rule matches "a last log line starting `No coordinator section matches --repo`", but that line never starts with that text. `execute_merge_pr` writes it with `logger.error`, and the console formatter adds a prefix: `ERROR: ` from `CleanFormatter`, or `<asctime> - <name> - ERROR - ` from `ExtraFieldsFormatter`. The operator reports the line verbatim, so the prefix match fails, and an unknown repo ends as a generic exit-2 stop instead of the ready-to-merge stop required by Acceptance. Change the rule to "a line containing `No coordinator section matches --repo`".

`pr_info/steps/summary.md:45` — high — Same error in the exact-strings list: "prefix is what `/epic_run` matches" fixes the wrong contract for steps 1, 2 and 4. It should say `/epic_run` matches the substring, because the log line carries a formatter prefix.

`pr_info/steps/step_1.md:48` — medium — "`/epic_run` matches its prefix `No coordinator section matches --repo`" repeats the prefix assumption. Make it a substring and keep the message text stable.

`pr_info/steps/step_2.md:69` — low — `list_pull_requests` has its own `except GithubException` that returns `[]` for every GitHub error, so 401/403 and rate limits also give `refused: no-pr`, not only 404/5xx/network. The epilog still says "auth error, rate limit → exit 2". `step_5.md:18` and `summary.md:24` should state that, with `--repo`, auth and rate-limit errors in the PR lookup also end as `no-pr`.

`pr_info/steps/step_2.md:67` — low — Building `PullRequestManager(**manager_kwargs(target))` before `list_remote_branches` changes checkout mode. A run without a token and with no matching branch now exits 2 instead of `refused: no-pr`, which contradicts "unchanged" in `summary.md:19`. Build the manager after the branch filter.

`pr_info/steps/step_3.md:35` — low — The comment claims runs in different repos "never share a log". The section form and the `owner/repo` form can produce the same name: section `a_b` and repo `a/b` both give `merge_pr_a_b_<N>.log`. Drop the claim or narrow it to the `owner/repo` form.

`pr_info/steps/step_4.md:44` — low — "Withdrawn while running" is not covered. After `TaskStop` the operator reports no log path, so the step should say the log is left for the end-of-run cleanup. Also, `delete_this_file` takes no glob: the cleanup of `.scratch/merge_pr_*.log` needs a `search_files` listing first.

`pr_info/steps/step_4.md:8` — low — The step edits `.claude/agents/epic-run-operator.md`, but `tests/icoder/test_repo_agents.py`, which checks `epic-run-operator`, is missing from the targeted test list.

**Decisions**:

tasks

- In pr_info/steps/step_4.md:40, change the unknown-repo rule from 'a last log line starting `No coordinator section matches --repo`' to 'a log line containing `No coordinator section matches --repo`'. `logger.error` adds a formatter prefix (`ERROR: ` or `<asctime> - <name> - ERROR - `), so the prefix match never fires.
- In pr_info/steps/summary.md:45, reword the exact-strings entry so `/epic_run` matches `No coordinator section matches --repo` as a substring, not a prefix. State that the log line carries a formatter prefix.
- In pr_info/steps/step_1.md:48, replace 'matches its prefix' with substring matching, and keep the requirement that the message text stays stable.
- In pr_info/steps/step_2.md:69, pr_info/steps/step_5.md:18 and pr_info/steps/summary.md:24, state that with `--repo`, `list_pull_requests` catches every `GithubException`. Auth (401/403) and rate-limit errors in the PR lookup therefore also end as `refused: no-pr`, not exit 2. Fix the epilog text that says 'auth error, rate limit → exit 2' to match.
- In pr_info/steps/step_2.md:67, build `PullRequestManager(**manager_kwargs(target))` after the `list_remote_branches` branch filter, so checkout mode without a token and with no matching branch still gives `refused: no-pr`, as summary.md:19 says ('unchanged').
- In pr_info/steps/step_3.md:35, drop the claim that runs in different repos 'never share a log', or narrow it to the `owner/repo` form. Section `a_b` and repo `a/b` both produce `merge_pr_a_b_<N>.log`.
- In pr_info/steps/step_4.md:44, cover the 'withdrawn while running' case: after `TaskStop` the operator reports no log path, so the log is left for the end-of-run cleanup. Also change that cleanup to list `.scratch/merge_pr_*.log` with `search_files` first, then delete each match with `delete_this_file`, which takes no glob.
- In pr_info/steps/step_4.md:8, add `tests/icoder/test_repo_agents.py` to the targeted test list, because the step edits `.claude/agents/epic-run-operator.md`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-11

**Findings**:

`pr_info/steps/step_4.md:47` — medium — The end-of-run cleanup lists `.scratch/merge_pr_*.log` and deletes every match. `.scratch/` is shared between sessions, and CLAUDE.md allows deleting only the files you wrote. So one `/epic_run` ending can delete a log that a concurrent session's running operator still has to read, or deliberately left in place. Today's rule deletes only `merge_pr_<N>.log` for this run's own issues. Narrow the cleanup the same way: delete only logs for this run's children, local `merge_pr_<N>.log` and sibling `merge_pr_<owner>_<repo>_<N>.log`. The same applies to `summary.md:40`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md:47, stop deleting every `.scratch/merge_pr_*.log` at the end of the run, because `.scratch/` is shared with other sessions. Delete only the logs of this run's own children: `merge_pr_<N>.log` for local issues and `merge_pr_<owner>_<repo>_<N>.log` for sibling-repo issues. Leave every other `merge_pr_*` log alone. Make the same change in pr_info/steps/summary.md:40.

**Changes**:

applied
applied

## Round 3 — 2026-12-11

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
