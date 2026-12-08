# Step 1 — `/epic_run` skill: lanes, work picker, held set, branch / merge / hand-off rules

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> First add the test in `tests/icoder/test_repo_skills.py` and update its docstring, run it and see the new test fail.
> Then rewrite `.claude/skills/epic_run/SKILL.md` and `.claude/skills/epic_run/watch_list_mode.md` as specified.
> Run the checks listed below, format, and make one commit. Don't touch any other file.

## Precondition

`.claude/skills/epic_run/SKILL.md` still has the sections `## Flow`, `## Series and dependencies`, `## Per sub-issue`, `## Merging`, `## Stops that need the user`, `## Status table`, `## Watching`, `## Trusted authors`, `## Writes without asking`, `## Logs`, `## Cross-repo`, and its frontmatter still lists `"Bash(git rebase *)"` and `"Bash(mcp-coder gh-tool merge-pr *)"`. If not (e.g. #1557 or #1643 landed first and reshaped them), write one line to `pr_info/.blocked.txt` naming the missing section, and stop.

## WHERE

- `tests/icoder/test_repo_skills.py`
- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`

## WHAT — test (write first)

In `tests/icoder/test_repo_skills.py`:

```python
GIT_BRANCH_TOOL = "mcp__mcp-workspace__git_branch"
MERGE_PR_GRANT = "Bash(mcp-coder gh-tool merge-pr *)"


def test_epic_run_is_user_only(repo_skills: dict[str, ClaudeSkill]) -> None:
    """``epic_run`` writes statuses, commits through ``commit-pusher`` and merges
    after the run's opt-in, so it must be user-only."""
    ...  # body unchanged


def test_epic_run_grants(repo_skills: dict[str, ClaudeSkill]) -> None:
    """``epic_run`` switches branches through MCP, may run ``merge-pr``
    and pre-approves no rebase."""
    tools = [str(entry) for entry in repo_skills["epic_run"].allowed_tools]
    assert GIT_BRANCH_TOOL in tools
    assert MERGE_PR_GRANT in tools
    assert not [entry for entry in tools if "git rebase" in entry]
```

Keep the docstring within the line limit, either as a one-line summary plus a body or by wrapping it. `test_epic_run_grants` fails until the frontmatter changes.

## HOW — integration

- Frontmatter `allowed-tools` is read by `mcp_coder.icoder.skills.load_skills` (already used by the fixture). Nothing else is wired.
- `epic_run` is user-only, so `test_repo_agents.py::test_preloaded_skill_tools_in_agent_tools` is unaffected.
- Deployed-prose tests: `tests/cli/commands/test_init_deployed_neutral.py` (no "pytest", "python", ".py", …) and `tests/cli/commands/test_init_deployed_paths.py` (a backticked `docs/…` or `tools/…` path needs "in the mcp-coder repository" on the same line).

## ALGORITHM — the work picker the prose describes

```
on start / resume / each event:
    rebuild status table from GitHub; from the journal: held set, latest merge opt-in,
        merge-self issues, clear-cut hand-offs handled (sub-issue + hand-off kind)
    walk epic order, skipping finished and held sub-issues:
    branch step pending -> no new lane; once no analyst / updater / approver agent runs -> run it
    else released 01b (every open blocker at status-99:merged, no open session) and a free lane -> final round
    else first bot-blocking human step -> run it
    else first unanalysed status-01 with a free lane -> early analysis
    status-10 row / PR created -> "Merging" (merge-pr if opt-in on, not merge-self, this repo; else ready-to-merge stop once)
    restart the watcher if the list isn't empty; every unheld sub-issue finished -> End
```

## DATA — target text

### `SKILL.md` frontmatter

Replace the `allowed-tools` list with:

```yaml
allowed-tools:
  - "Bash(tools/jenkins_watch.sh *)"
  - "Bash(tools/jenkins_watch_follow.sh *)"
  - TaskStop
  - mcp__mcp-workspace__git_branch
  - mcp__mcp-workspace__github_issue_set_status
  - "Bash(mcp-coder gh-tool merge-pr *)"
```

The other frontmatter keys stay unchanged.

### Intro paragraph

Replace "you work through the epic's sub-issues in order" with "you work through the epic's sub-issues in epic order". The rest of the intro and the "Pointers" paragraph stay.

### Replace `## Flow` and `## Series and dependencies` with one `## Flow` section

```markdown
## Flow

- Read the epic's sub-issues with `github_subissue_list`, `max_results` above the default.
- Children in other repos aren't linked; the epic's text lists them as `owner/repo#N`. They come in the order the text lists all children; if it lists only the other-repo ones, they come after the linked sub-issues.
- The epic carries the ignore label `Epic` (or `Overview`) and is assigned to the user; sub-issues stay unassigned.
- Build and show the status table ("Status table"). Start and resume are the same: the table comes from GitHub; from the journals (all of the epic's dated `<epic>_<date>.md` journals, oldest first, the latest line wins; `<epic>_bash_commands.md` is not one of them) come the held set, the latest merge opt-in line (on / off), the `merge-self` sub-issues and the clear-cut hand-offs handled so far (sub-issue + hand-off kind); the first watcher start uses `--watch-only` (`watch_list_mode.md`).
- A sub-issue is finished when it is closed, or open at `status-99:merged`.
- **Dependencies** are the native blockers (the `Blocked by:` line). The epic order only sets the order in which work is picked up. The bots run every approved sub-issue; you don't limit them (capacity is the coordinator's).
- **Lanes:** a lane is one `issue_analyse_supervisor` run. It is busy from the analyst launch until the approval returns; the updater and approver phases count. At most two lanes at a time.
- **Held set:** the user can hold sub-issues (e.g. a later phase) and release them. A held sub-issue gets no analysis and no approval. Each hold and release is a journal line (`hold` / `release`); on resume, read them from the journal.
- **Work picker:** walk the epic order, skip finished and held sub-issues, and take the first work of the highest kind:
  1. a released `status-01b` sub-issue → its final round in a free lane ("Analysis");
  2. a human step that blocks the bots (failure label, `status-17f-tasks`, a clear-cut hand-off, a PR-triage step) → run it ("Per sub-issue");
  3. an unanalysed `status-01` sub-issue without an open question to the user → early analysis in a free lane.

  A pending branch step (any step that switches off `main`: a clear-cut fix, a failure-label step, `status-17f-tasks`, PR triage) overrides this order: launch no new lane, not even a released `status-01b` final round; wait until no analyst, updater or approver agent is running (a lane parked on an unanswered question to the user doesn't count), run the branch step, then resume the picker. No lane free → wait for the next event. Branch mechanics: "Branches".
- Bot steps and `status-10` → the watcher ("Watching"); at `status-10` also "Merging".
- On each event: rebuild the table, act, run the work picker, restart the watcher if the list isn't empty. Every unheld sub-issue finished → "End".
```

### `## Per sub-issue` — new text

Replace the whole section with the following. Bullets marked *(keep)* keep their current wording.

```markdown
## Per sub-issue

- **Analysis:** follow `issue_analyse_supervisor`, one run per lane. Approvals go through `issue-approver` once no questions remain; the launch prompt states that no open questions remain.
  - Early analysis: every unheld `status-01` sub-issue, in epic order, as lanes free up. Approve as soon as no question remains: 01→01b while a native blocker is open (it waits at `status-01b:analysed-awaiting-blocker` and is not planned), else 01→02.
  - Final round: the re-analysis at `status-01b`, ending 01b→02. `issue_analyse_supervisor` defines what it checks.
    - When: once the sub-issue is released, i.e. every open blocker on its `Blocked by:` line is at `status-99:merged` (normally `blocked_by_open` is 0; a blocker merged into a non-default base stays open at `status-99:merged` and counts as resolved). The park gate only parks (02 with an open blocker → 01b); it never releases.
    - Who: you, in a free lane. Skip a sub-issue that already has an open session (hub / vscodeclaude).
    - Before it starts: each closed blocker has a merged PR ("Merged-PR lookup"). None → "Unexpected state".
- **Other human steps:** one at a time.
  - Read the step skill's `SKILL.md` and follow it, naming your deltas (user-only skills can't be invoked). Invoke `check_branch_status` directly. *(keep)*
  - `status-04` / `status-07` and failure labels are stops. Exceptions:
    - a transient failure (Jenkins agent offline, API 529, `claude -p` exit 1 with no error text, network timeout, `git push` "remote rejected (failed)" on the GitHub side) → set the retry label once without asking; a second failure → ask. The retry label is listed in the failure label's owner doc, named in step 3 of `docs/processes-prompts/processes/failure-handling.md` in the mcp-coder repository;
    - `status-17f-tasks` → … *(keep the current bullet)*;
    - a clear-cut hand-off: the hand-off at `status-04`, `status-07` or a failure label names a fix that is concrete, small (one or two files) and uncontested (no options, no scope change), on a sub-issue in this repo → make the fix on the issue branch ("Branches"), commit and push through `commit-pusher` (the launch prompt names the exact file paths and the commit message), then promote: `status-04` → `status-05:plan-ready`; `status-07` → `status-17:code-review-bot`, or `status-08:ready-pr` when the hand-off reason is already resolved and nothing needs fixing; a failure label → its retry label, found as for a transient failure. One clear-cut hand-off per sub-issue per hand-off kind (a `status-08` promotion without a fix counts), counted from the journal (also after a resume). Never commit through the GitHub contents API.
- **Approvals:** only 01→02 or 01→01b, and 01b→02, through `issue-approver`. 04→05 and 07→08 are the user's, except after a clear-cut hand-off.
- **Branches:**
  - Switch to an issue's branch whenever the step's skill works on the current branch, including failure labels, `status-17f-tasks`, PR triage and clear-cut fixes: the linked branch (`github_issue_view(include_linked_branches=True)`), else (GitHub removes it once a PR is open) the `Branch:` line of `check_branch_status(issue=N, ci_timeout=0)`; then `git_branch(name, update=True)`. Never create one. A diverged branch (switched to but not updated) is a stop; never reset.
  - Branch steps only while no analyst, updater or approver agent is running: they read the shared checkout. A lane parked on an unanswered question to the user doesn't count. A pending branch step blocks every new lane, a released `status-01b` final round included: wait until those agents have finished, run the branch step, then resume the work picker ("Flow"). No new lane starts while the checkout is on an issue branch.
  - Return to `main` after each branch step, then restart the watcher.
  - Delete the local issue branch from `main` after each step (`git_branch_delete`). If it refuses, leave the branch and mention it. *(keep)*
  - Never rebase or force-push an issue branch unless the user asks. Rebasing is automated (rebase gate, `status-71` fix-conflict); its failure is a stop.
  - Between steps, delete only the untracked `pr_info/` files your own steps wrote. Any other untracked file is a stop. *(keep)*
- **Updating the base branch** after a merge into it (another repo's merge needs no local update):
  - `git` `status` with `--branch` must show the base branch (normally `main`) and a clean tree. Anything else → stop; never rebase, reset or switch someone else's checkout.
  - Not while another agent works on a branch in the shared checkout (e.g. a rebase the user asked for). Allowed while lanes run.
  - Then `git_branch(name=<base>, update=True)`; not updated → stop.
  - Restart the watcher after updating.
- **After a merge:** a merge counts only once `github_pr_view` shows the PR as merged, or the issue carries `status-99`. Then update the base branch.
- **Merged-PR lookup** (closed blocker, or a `status-10` entry without an open PR): *(keep the three sub-bullets)*
- **End:** every unheld sub-issue finished → report, listing the held ones; offer to close the epic only when none are held; delete the run folder.
```

Removed: the `**Resume:**` bullet, "After its predecessor has merged …", "Continue with the next sub-issue", `git fetch` + `git rebase origin/<base>`, the **PR lookup** bullet (replaced by `check_branch_status(issue=N, ci_timeout=0)` in "Branches" and "Status table"). The merge rules live only in `## Merging`; "Per sub-issue" has no merge bullet.

### `## Merging` — changes only

Replace the **When** bullet with the bullets below. **How**, **Merged**, **Refused `dirty` / `ci-failed`** and **Any other refusal** stay unchanged (including "Watcher restarts … never stop a running `merge-pr` task" under **How**). The "Only this repo" bullet is dropped: its rule moves into the stop bullet.

```markdown
- **Opt-in:** off by default. The user switches it on (e.g. "merge on my own for this run") or off (e.g. "stop merging") at any point → a journal line each; the latest one counts, also on resume.
- **`merge-self #N`:** the user names a sub-issue they merge themselves (e.g. "I merge #N myself") → a journal line, read on resume; the status table shows `merge-self`.
- **Ready-to-merge stop instead of `merge-pr`:** opt-in off, a `merge-self` sub-issue, a child in another repo (the command works on the local repository only), or the installed `mcp-coder` has no `merge-pr` (its output says `invalid choice: 'merge-pr'`; match that text, not the exit code). Say "PR #N for #X is ready to merge" once per issue per session, with the readiness state from the status table's `check_branch_status` (CI pending or red, non-green checks, the mergeable state; none when the lookup fails). Never merge any other way (Bash `gh`, direct API calls).
- **When:** otherwise `mcp-coder gh-tool merge-pr <N>` on the first `status-10` sighting of an issue in the session (switching the opt-in on counts as a new sighting for every sub-issue at `status-10`); again only after the issue was seen at another label and came back to `status-10`.
  - Not on every `PR created` line: the watcher repeats it on each restart.
  - Never while a `merge-pr` run for that issue is still running.
  - At most 3 runs per issue per session, then a stop.
- **Withdrawn while running:** the user switches the opt-in off or names the issue `merge-self` while its `merge-pr` task runs → `TaskStop` that task (it writes nothing before its final merge call). Its output already shows `merged PR #` → handle it as "Merged".
```

### `## Stops that need the user` — changes only

- **Plan / code review labels**: the line starts as below, rest unchanged:
  ```markdown
  - **Plan / code review labels** (`status-04`, `status-07`), unless clear-cut ("Per sub-issue"): report and ask the user to review and approve themselves …
  ```
- New bullet after it: `- **A second clear-cut hand-off** of the same kind on one sub-issue.`
- **Merge**: replace the bullet and its two sub-bullets with:
  ```markdown
  - **Merge:**
    - The ready-to-merge stop ("Merging").
    - A `merge-pr` stop as in "Merging": a refusal other than `dirty` / `ci-failed`, exit 2, a 4th run.
  ```
- **A failure that isn't transient**: the line becomes:
  ```markdown
  - **A failure that isn't transient or clear-cut** (failure label, `RESULT: problem`): diagnose, then ask.
  ```
- New bullet:
  ```markdown
  - **Branch state:** the `git status --branch` check fails, a switch finds a diverged branch, or the automated rebase fails. Never reset.
  ```
- Replace "**Rebasing the issue's own branch:** ask first." with "**Rebasing an issue's branch:** only when the user asks."
- **Unexpected state**: replace "a dependency closed without a merged PR" with "a closed blocker without a merged PR".
- All other bullets unchanged (`stuck` and the waiting pickup label too).

### `## Status table` — new text

```markdown
## Status table

- Columns: issue | state | status label | branch / PR. A held sub-issue shows `held` in `state`; a `merge-self` sub-issue shows `merge-self` there.
- Show it at start and after each event, rebuilt from GitHub each time: `github_issue_view(include_comments=False, include_linked_branches=True)` per open sub-issue; from `status-10` on, `check_branch_status(issue=N, ci_timeout=0)` (`reference_name` for another repo's child) for the branch / PR column and the readiness state shown in the ready-to-merge stop (not a merge gate).
- An open `status-99:merged` sub-issue is shown as finished and needs no step.
- **Event:**
  - a watcher `RESULT:`, a finished step, a lane's approval returning, a user message, or the follower's `<entry> PR created` line;
  - a `PR created` line or a `status-10` row → "Merging" (`merge-pr`, or the ready-to-merge stop); no other ready-to-merge message;
  - all other Monitor lines: one short line, no tool calls.
```

The "Check the predecessor …" bullet is gone; the blocker check lives in "Analysis".

### `## Watching`, `## Trusted authors`, `## Cross-repo`

Unchanged.

### `## Writes without asking` — new list

```markdown
- The flow's workflow status changes: the 01→02 or 01→01b approval and 01b→02 once no questions remain, the step skills' promotions, `status-17:code-review-bot` after `status-17f-tasks`, the promotions after a clear-cut hand-off.
- The first retry label after a transient failure.
- `status-99:merged` — after a watcher-reported merge while the issue is open (`from_status` guard, `watch_list_mode.md`); after the session's own `merge-pr` merge, open or closed, without a guard.
- The analysis's issue edits.
- Clear-cut fixes on the issue branch, committed and pushed through `commit-pusher`.
- Fast-forwarding the base branch ("Updating the base branch").
- The squash-merge by `merge-pr` while the opt-in is on ("Merging").
- The journal and the Bash log.
- What a step's own skill writes (commits, pushes, `pr_comment_triage`'s PR replies, comments and thread resolves).
```

The closing paragraph ("Everything under … doesn't apply here.") stays.

### `## Logs` — new text

```markdown
## Logs

- Journal: `.scratch/logs/epic_run/<epic>_<date>.md`, one line per action: `HH:MM | #N | action | reason`. These are journal lines too and are read on resume from the journals (all of the epic's dated `<epic>_<date>.md` journals, oldest first, the latest line wins; `<epic>_bash_commands.md` is not one of them): `hold` / `release`, merge opt-in `on` / `off` (`#N` = the epic), `merge-self #N`, and each clear-cut hand-off (a fix, or a `status-08` promotion without one) as `HH:MM | #N | clear-cut fix | <hand-off kind: status-04, status-07 or the failure label>`.
- Bash log: `.scratch/logs/epic_run/<epic>_bash_commands.md`, one per epic, appended across runs. One line per command run outside MCP tools: `HH:MM | category | command (shortened) | why no MCP tool`. Input for MCP-gap analysis.
- Kept: no session deletes either.
- Nothing is posted to GitHub as a log.
```

### `watch_list_mode.md`

In the `your-turn <entries>` row, replace the Action cell with:

```markdown
As `SKILL.md` "Per sub-issue": run the step, or stop where "Stops that need the user" says so (`status-04`, `status-07`, failure labels, unless the hand-off is clear-cut)
```

Nothing else changes in this file.

## Self-check before the checks

Search `SKILL.md` for: "strict", "at most one sub-issue", "next not-yet-analysed", "predecessor", "active sub-issue", "git rebase", "merge tool", `("PR lookup")` (with the quotes, so "Merged-PR lookup" doesn't match), `**Resume:**`, "#15", "#16". None may remain, except "rebase" in "Rebasing is automated", "status-71 fix-conflict" and the `rebase` step-skill mentions. `merge-pr` must still appear in the frontmatter and in "Merging".

## Checks (all must pass)

- `run_pytest_check(extra_args=["-n", "auto", "tests/icoder/test_repo_skills.py", "tests/icoder/test_repo_agents.py", "tests/cli/commands/test_init_deployed_neutral.py", "tests/cli/commands/test_init_deployed_paths.py"])`
- The fast unit test run from `.claude/CLAUDE.md`, plus `run_pylint_check` and `run_mypy_check`.
- `check_file_size` (`SKILL.md` stays well below the limit).
- `run_format_code`, then one commit, e.g. `docs(epic_run): parallel analysis lanes, work picker and manager rules`.
