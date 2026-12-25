# Step 3: `/epic_run` with a feature branch

## LLM prompt

Read `pr_info/steps/summary.md` and the "Decisions" and "`/epic_run` part" sections of
issue #1997, then implement this step (`pr_info/steps/step_3.md`): add one section
"Issues with a non-default base" to `.claude/skills/epic_run/SKILL.md`, add one-line
pointers to it in the existing sections listed below, and update `watch_list_mode.md` and
`.claude/agents/epic-run-operator.md`. Skill and agent text only, no code. One commit.

Precondition: `SKILL.md` has the sections/bullets "Updating the base branch", "After a
merge", "End", "Merged blocker still open", "Writes outside the flow" and "Writes without
asking". If one is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`
- `.claude/agents/epic-run-operator.md`

## WHAT

### New section in `SKILL.md`: "Issues with a non-default base"

Place it after "Per sub-issue". Content (short bullets, the skill's style):

- **Scope:** per merged PR / per issue, not per epic. Base = the `into <base>` of the
  `merged PR #` line, else the PR's base from `github_pr_view`; before an analysis, the
  issue's `### Base Branch` from a trusted body (`github_issue_view`). Base `main` → the
  usual rules.
- **After a merge into it:** no local base-branch update. The skip comes before the
  `git status --branch` check.
- **Every analysis round** (early or final, first or follow-up): `git` `fetch` origin
  first (the skipped update was also the fetch), then add to the analyst launch prompt:
  - read `origin/<base>`, not the checkout: `git diff HEAD origin/<base>` for what differs,
    `git show origin/<base>:<path>` (with `max_lines`) for files in that diff;
  - a reference project: `git diff origin/<default branch> origin/<base>` and the same
    `git show`, both with `reference_name` (the reference file tools read the upstream
    default branch);
  - `search_files`, `find_references` and all checks see only the checkout; behaviour of
    code that exists only on the feature branch can't be probed → report it as analytical.
  `issue_analyse_supervisor` stays unchanged.
- **Close after the merge:** `merge-pr` (and the bot) close the issue with a comment.
  An operator report quoting a line with `close it by hand` → one line to the user
  ("close #N by hand") and a journal line; no stop; `status-99:merged` is still set.
- **Merged but still open:** a PR merged into a non-default base whose issue is still
  open outside a finished own `merge-pr` run (withdrawn task, merge found by the
  Merged-PR lookup, a resumed run) → one line: "close #N by hand".
- **End:** a member with a non-default base → don't offer to close the epic; one line:
  the final PR from the feature branch to `main` is still open and closes the epic.
  `/epic_run` neither creates that PR nor closes the epic.

### Pointers / edits in existing `SKILL.md` text

- "Per sub-issue" → **Analysis**: issue with a non-default base → launch prompt addition
  and fetch ("Issues with a non-default base").
- "Per sub-issue" → **Final round**, the note "also one at `status-99:merged` (merged
  into a non-default base)": such blockers are now normally closed after the merge
  ("Issues with a non-default base"); the rule applies only when the close did not happen.
- **Updating the base branch** (first bullet): merged into a non-default base → no local
  update ("Issues with a non-default base"); applies per merged PR, base `main` members
  still get it.
- **After a merge**: "Then update the base branch" → only for the default base.
- **End**: the "offer to close the epic" clause gets the exception above.
- **Merged blocker still open** (stop): stays; add that mcp-coder's merges normally close
  such blockers, so the stop is the fallback (older installed mcp-coder, a GitHub-button
  merge, a failed close).
- **Writes outside the flow**: "closing … an issue" — except the close and comment by
  `merge-pr` after a merge into a non-default base. The cross-repo clause ("writes in
  another repo beyond … the `merge-pr` merge and `status-99:merged` after it") also lists
  the issue close and comment that `merge-pr --repo` makes in a sibling repo after such a
  merge.
- **Writes without asking**: the `merge-pr` bullet also covers its close and comment;
  "Fast-forwarding the base branch" — only for a default base.

### `watch_list_mode.md`

- The "Merged blocker still open" bullet: same fallback note as in `SKILL.md`.
- The `your-turn <entry> status-10:pr-created (no open PR)` row: merged into a
  non-default base with the issue still open → also the "close #N by hand" line
  ("Issues with a non-default base"), besides setting `status-99:merged`.

### `.claude/agents/epic-run-operator.md`

In the `merge` operation's report: also quote verbatim every log line containing
`close it by hand`.

## HOW / ALGORITHM / DATA

No code. The fixed phrase is `close it by hand` (step 1's `_CLOSE_BY_HAND`); spell it
identically in all three files.

## TESTS

None new. Must still pass: `tests/cli/commands/test_init_deploy_skills.py` (file names
unchanged), `tests/icoder/test_repo_skills.py` and `tests/icoder/test_repo_agents.py`
(both parse the edited `.claude/skills/epic_run/SKILL.md` and
`.claude/agents/epic-run-operator.md`: user-only flag, grants, hook matcher).
Slow / integration tests exercising this step: none.
