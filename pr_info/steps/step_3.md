# Step 3 — `/epic_run` delegates to `epic-run-operator`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> Check the precondition first. TDD: update `tests/icoder/test_repo_skills.py` first, then
> edit `.claude/skills/epic_run/SKILL.md` and `watch_list_mode.md`.
> Run mypy, ruff and the targeted pytest (unit-marker filter from CLAUDE.md, `extra_args=[
> "tests/icoder/test_repo_skills.py", "tests/cli/commands/test_init_deployed_neutral.py",
> "tests/cli/commands/test_init_deployed_paths.py"]`), format, commit once.

## Precondition — live test (Acceptance 1)

`github_issue_view(1724)`: a comment by a trusted author (not inside an `<untrusted>` fence)
contains the line `live test: background-ok`. That token means all three Acceptance 1 checks
passed (summary, "Live-test gate"): (a) no prompt after several user replies, (b) the result
line and the exit-2 log line reach the agent, (c) `TaskStop` ends the `merge-pr` process.
Anything else — no such comment, or `live test: redirect-fallback`, or
`live test: stop-failed`, or `live test: failed` — → write one line to
`pr_info/.blocked.txt` (e.g. `step 3: live test outcome missing or not background-ok`) and
stop. The redirect fallback changes step 1's regex and step 2's agent body and needs a plan
update first; `stop-failed` is reported to the user and stops the issue.

## WHERE

- modify `tests/icoder/test_repo_skills.py`
- modify `.claude/skills/epic_run/SKILL.md`
- modify `.claude/skills/epic_run/watch_list_mode.md`

## WHAT — tests (`tests/icoder/test_repo_skills.py`)

- Remove `"epic_run"` from `STATUS_SKILLS` (its status writes now go through the agent).
- Rewrite `test_epic_run_grants`:

  ```python
  def test_epic_run_grants(repo_skills: dict[str, ClaudeSkill]) -> None:
      """``epic_run`` grants no write tool itself and pre-approves no rebase.

      Merging, branch switches / deletes and its status writes go through the
      ``epic-run-operator`` agent, whose hook grant outlives the user's reply.
      """
      tools = [str(entry) for entry in repo_skills["epic_run"].allowed_tools]
      for grant in (GIT_BRANCH_TOOL, SET_STATUS_TOOL, MERGE_PR_GRANT):
          assert grant not in tools
      assert not [entry for entry in tools if "git rebase" in entry]
  ```
- Update `test_epic_run_is_user_only`'s docstring: "commits through `commit-pusher`, merges
  through `epic-run-operator` after the run's opt-in".

## WHAT — `SKILL.md`

Edit only what the decision needs; keep wording elsewhere.

1. **Frontmatter `allowed-tools`** → only:
   ```yaml
   allowed-tools:
     - "Bash(tools/jenkins_watch.sh *)"
     - "Bash(tools/jenkins_watch_follow.sh *)"
     - TaskStop
   ```
2. **New section `## Operator`**, directly before `## Per sub-issue`:
   - Branch switches and deletes, `merge-pr` and your own status writes go through the
     `epic-run-operator` agent: its hook grant holds for the whole run, a skill grant ends at
     the user's reply. One operation per launch; the launch prompt names it:
     `merge <N>`, `switch <branch>` (add "update" for `update=True`), `delete <branch>`, or
     `status` with number, status, `from_status` (mandatory except `status-99:merged` after
     your own merge) and `reference_name` for another repo.
   - `status` and `from_status` in the launch prompt are always full `status-*:…` label
     names (e.g. `status-17f-tasks:code-review-open-tasks`, never `status-17f-tasks`): the
     operator passes them verbatim and the status tool accepts only existing label names.
   - `merge` → launch in the background; branch and status operations in the foreground.
   - A report that the call prompted, was refused or failed → a stop.
   - Your own status writes, all through the operator: the retry label after a transient
     failure (`from_status` = the full failure label name); `status-17:code-review-bot` after
     `status-17f-tasks:code-review-open-tasks`
     (`from_status="status-17f-tasks:code-review-open-tasks"`); after a clear-cut fix
     `status-07:code-review` → `status-17:code-review-bot`
     (`from_status="status-07:code-review"`) and a failure label → its retry label (both full
     names); `status-99:merged` ("Merging", and `watch_list_mode.md`).
   - Clear-cut `status-04:plan-review` → `status-05:plan-ready` and `status-07:code-review` →
     `status-08:ready-pr`
     go through `issue-approver` (launch prompt: issue number, no open questions remain), once
     the checkout is back on `main`. This launch is not a lane.
3. **Per sub-issue → transient failure:** "set the retry label once without asking" → add
   "(through `epic-run-operator`)".
4. **Per sub-issue → `status-17f-tasks`:** "set `status-17:code-review-bot`" → "set
   `status-17:code-review-bot` through `epic-run-operator`".
5. **Per sub-issue → clear-cut hand-off, "then promote: …":** append "(routes: "Operator")".
6. **Approvals:** "Only 01→02 or 01→01b, and 01b→02, through `issue-approver`. 04→05 and 07→08
   are the user's, except after a clear-cut hand-off." → "… through `issue-approver`; 04→05
   and 07→08 are the user's, except after a clear-cut hand-off (then through `issue-approver`,
   "Operator")."
7. **Branches:**
   - "then `git_branch(name, update=True)`" → "then `epic-run-operator` `switch <name>` with
     update".
   - "Return to `main` after each branch step" → "Return to `main` after each branch step
     (`epic-run-operator` `switch main`)".
   - "Delete the local issue branch from `main` after each step (`git_branch_delete`)." →
     "(`epic-run-operator` `delete <branch>`)".
8. **Updating the base branch:** "Then `git_branch(name=<base>, update=True)`" → "Then
   `epic-run-operator` `switch <base>` with update".
9. **Merging:**
   - Ready-to-merge stop: keep the `invalid choice: 'merge-pr'` rule; it is read from the
     operator's report.
   - **When:** "`mcp-coder gh-tool merge-pr <N>`" → "`epic-run-operator` `merge <N>`";
     "Never while a `merge-pr` run for that issue is still running" → "… while an operator
     `merge` task for that issue is still running".
   - **Withdrawn while running:** → "`TaskStop` the operator task, then always check
     `github_pr_view`: merged → handle it as "Merged"."
   - **How:** → "Launch the operator in the background (worst case about 18 min). Read the
     result from its report: the line starting `merged PR #` or `refused: `, the exit code, and
     on exit 2 a log line." Watcher restarts never stop a running operator `merge` task.
   - **Merged:** "set `status-99:merged` without a `from_status` guard" → "launch the operator
     with `status`, `status-99:merged`, no `from_status`, and the PR number (it confirms the
     merge with `github_pr_view` first)".
10. **Watching:** "A watcher restart never stops a running `merge-pr` task." → "… a running
    operator `merge` task."
11. **Writes without asking:** first bullet ends "…, the promotions after a clear-cut hand-off
    ("Operator")."; the closing paragraph's "permission prompts still appear for tools
    outside the allow list" → "the operator, `issue-approver` and `commit-pusher` carry the
    write tools, so they don't prompt; other tools outside the allow list still do".

Prose tests: no "python", ".py", "pytest"; a backticked `tools/…` path needs "in the
mcp-coder repository" on the same line.

## WHAT — `watch_list_mode.md`

Row `done <entry> merged #<pr> into <base>`: "set `status-99:merged`
(`github_issue_set_status`, `from_status="status-10:pr-created"`, …)" → "set
`status-99:merged` through `epic-run-operator` (`status`, `from_status="status-10:pr-created"`, …)".

## Done when

Targeted tests pass; mypy and ruff clean; `search_files` on `.claude/skills/epic_run/` for
`git_branch(`, `git_branch_delete` and `github_issue_set_status` finds no direct call left
(except the operator description); one commit:
`fix(epic_run): route merge, branch and status writes through epic-run-operator`.
