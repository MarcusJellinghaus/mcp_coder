# review-implementation review log 1

## Round 1 — 2026-12-25

**Findings**:

.claude/skills/epic_run/SKILL.md:154 — high — The final-PR body always writes `Closes #<epic>`. Take an epic in another repo (`--repo`) whose members are all in this repo: the "members in other repos" exclusion doesn't apply, so the PR closes an unrelated issue #<epic> in this repo. It must write `Closes <owner>/<repo>#<epic>` when the epic lives in another repo, the form `docs/repository-setup/github.md` step 4 uses.
.claude/skills/epic_run/SKILL.md:90 — low — The "Flow" definition of the run branch says "the run's open sub-issues", and line 20 defines those to include `added` outside blockers from `run.toml`. Start step 5 (line 34) leaves `added` out. Read the "Flow" way, one added outside blocker with base `main` turns the run branch into `main`. The definition should name the same member set as Start step 5.
.claude/skills/epic_run/SKILL.md:156 — low — The "some held" line says this repo's final PR "closes the epic". That is wrong when the run has members in other repos: line 154 says this repo's final PR then leaves the epic out, and the last final PR names it.
.claude/skills/epic_run/SKILL.md:230 — low — Cleanup's `switch main` with update says nothing about a failed or not-updated switch. Every other run-branch switch says "not updated → stop". When the user stops the run mid-branch-step or with a dirty tree, the outcome is undefined.

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md around line 154, make the final-PR body write `Closes <owner>/<repo>#<epic>` when the epic lives in another repo (run started with `--repo`), and `Closes #<epic>` only when the epic is in this repo. Use the same form as `docs/repository-setup/github.md` step 4.
- In .claude/skills/epic_run/SKILL.md around line 90, change the 'Flow' definition of the run branch so it names the same member set as Start step 5 (line 34): the run's open sub-issues, without the `added` outside blockers from `run.toml`. Then an added outside blocker based on `main` cannot turn the run branch into `main`.
- In .claude/skills/epic_run/SKILL.md around line 156, fix the 'some held' line so it no longer says this repo's final PR always closes the epic. Make it match line 154: when the run has members in other repos, this repo's final PR leaves the epic out and the last final PR closes it.
- In .claude/skills/epic_run/SKILL.md around line 230, say what Cleanup does when the `switch main` with update fails or doesn't update (for example a dirty tree, or a run stopped in the middle of a branch step). Use the same 'not updated → stop' handling as the other run-branch switches.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
