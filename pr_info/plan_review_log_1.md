# review-plan review log 1

## Round 1 — 2026-12-02

**Findings**:

pr_info/steps/step_4.md:151 — high — The "Trusted authors" rule says to treat any GitHub read route that shows no untrusted markers as untrusted. This contradicts the issue, which means routes not listed under "Trust formats per tool". `github_pr_view` and `check_branch_status` never mark trusted text and withhold untrusted text. Under this rule the manager would treat trusted PR bodies and trusted failure comments as untrusted. That causes extra stops in failure diagnosis, the `status-17f-tasks` path and the merged-PR lookup. Fix: name the marker formats per route (fences / row prefix / withheld-count) and say that on the withholding routes all shown text is trusted.

pr_info/steps/step_4.md:105 — medium — The base branch is updated with `git rebase origin/<base>` but no `git fetch` comes first. `origin/<base>` is then stale, the rebase does nothing, and the next sub-issue's full analysis and the watcher run against code from before the merge. Add `git fetch` (via the `git` MCP tool) before the rebase.

pr_info/steps/step_4.md:91 — low — "Failure labels are stops. Exception: `status-17f-tasks`" leaves out the transient-failure exception: retry label once without asking. The Stops section (line 117) and the issue have that exception, so the skill text would contradict itself. Add the exception here, or say "non-transient failure labels".

pr_info/steps/step_4.md:130 — low — "Look up the PR" leaves out the route the issue gives: linked branch → `github_search("head:<branch> is:pull-request")` → `github_pr_view` for number and base. The manager needs the base for the non-default-base wording of the ready-to-merge message at line 118.

pr_info/steps/step_4.md:96 — low — The branch bullet says only *when not* to switch ("only when one exists"). It leaves out the issue's rule on when to switch: whenever a branch exists and the step's skill works on the current branch, including failure labels and `status-17f-tasks`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md:151 (Trusted authors rule), replace the 'treat any read route showing no untrusted markers as untrusted' wording: name the marker format per route (untrusted fences for issue view, '[untrusted @login]' row prefix for list/search/sub-issue list, withheld-count for github_pr_view and check_branch_status), apply the untrusted default only to routes not listed under 'Trust formats per tool', and state that on the withholding routes all shown text is trusted.
- In pr_info/steps/step_4.md:105, add a `git fetch` step (via the `git` MCP tool) before `git rebase origin/<base>` so the rebase runs against the post-merge base.
- In pr_info/steps/step_4.md:91, make the failure-label rule match the Stops section (line 117): add the transient-failure exception (retry the label once without asking) next to the `status-17f-tasks` exception, or reword to 'non-transient failure labels are stops'.
- In pr_info/steps/step_4.md:130, spell out the PR lookup route from the issue: linked branch → `github_search("head:<branch> is:pull-request")` → `github_pr_view` for PR number and base branch, and note that the base feeds the non-default-base wording of the ready-to-merge message (line 118).
- In pr_info/steps/step_4.md:96, state when to switch branch: whenever a linked branch exists and the step's skill works on the current branch, including failure labels and `status-17f-tasks`.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-02

**Findings**:

pr_info/steps/step_3.md:26 — medium — "Restart it with the remaining entries" comes from the watcher docstring, but it conflicts with step 4's rule that the watch list is rebuilt from the status table on every event. Under strict order the list usually holds one entry. Read literally, "remaining entries" is then empty, so the watcher is not restarted after the manager sets a retry label or hands the issue back to the bots. Fix: restart with the list rebuilt from the status table (open sub-issues at a bot step or `status-10`), which includes the entry just acted on.
pr_info/steps/step_4.md:94 — low — "Commit through `commit-pusher`" does not say what the launch prompt must hold. The agent's scope check needs the exact files (those `/implementation_finalise` changed, per `git status`) and a commit message; without them it stops and reports. Name both.
pr_info/steps/step_4.md:114 — low — The merged-PR lookup leaves out the issue's rule for an untrusted PR, whose body `github_pr_view` withholds: match by head branch `<N>-…` only.

**Decisions**:

tasks

- In pr_info/steps/step_3.md:26, replace 'restart it with the remaining entries' with: restart the watcher with the watch list rebuilt from the status table (open sub-issues at a bot step or `status-10`), including the entry just acted on, so it matches step 4's rebuild-on-every-event rule.
- In pr_info/steps/step_4.md:94, state what the `commit-pusher` launch prompt must contain: the exact file paths `/implementation_finalise` changed (taken from `git status`) and the commit message.
- In pr_info/steps/step_4.md:114, add the issue's rule for the merged-PR lookup when the PR author is untrusted and `github_pr_view` withholds the body: match the PR by head branch `<N>-…` only.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-02

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
