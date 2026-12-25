# Step 1 — `/epic_run` works on the run branch

## LLM prompt

Read `pr_info/steps/summary.md` (design change 1) and this file. Implement step 1 only: edit
`.claude/skills/epic_run/SKILL.md` and `.claude/skills/epic_run/watch_list_mode.md` as
described below. Keep the skills' terse style; change wording only where listed. Do not touch
frontmatter. Run the project's checks and the tests named below, then commit (one commit).

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`

## WHAT

No code. Text edits:

1. **Definition** — in "Flow", add a bullet **Run branch**:
   - epic mode: the `### Base Branch` shared by the run's open sub-issues in this repository
     (none open → all of them, closed ones included, e.g. on a resume); read from trusted
     bodies only (`github_issue_view`); a missing section or an untrusted body counts as
     `main`; all the same and not `main` → that branch, else `main`;
   - list mode: always `main`.
2. **Start** — new step after "Trust check", before "Watcher" (renumber the later steps):
   **Run branch**: members in this repo = the epic's linked sub-issues (`github_subissue_list`,
   open and closed) plus `## Children in other repos` refs naming this repo; work out the run
   branch (definition above). Not `main` → the `git status --branch` check of "Updating the
   base branch" (showing `main` or the run branch, clean tree), then `epic-run-operator`
   `switch <run branch>` with update; not updated → stop. Journal `run branch <name>`.
3. **Replace `main` by "the run branch"** in these rules:
   - "Flow": "any step that switches off `main`";
   - "Operator": `issue-approver` launch "once the checkout is back on `main`";
   - "Branches": "only once the checkout is back on `main`"; "Return to `main` after each
     branch step (`epic-run-operator` `switch main`); back on `main`, re-arm …" →
     `switch <run branch>`; "Delete the local issue branch from `main`";
   - "Updating the base branch": "back on `main`" (twice); "`git status --branch` must show
     the base branch (normally `main`)" → the run branch; the first bullet ("A merge into a
     non-default base → no local update … members with base `main` still get it") → "a merge
     into a base other than the run branch → no local update; members with the run branch as
     base still get it"; "switch <base>" → `switch <run branch>`;
   - "After a merge": "only for the default base" → "only when the base is the run branch";
   - "Per sub-issue", Analysis: "An issue with a non-default base" → "An issue whose base is
     not the run branch";
   - "Watching": "Start the watcher and re-arm its Monitor only from `main`";
   - "Writes without asking": "Fast-forwarding the base branch, only for a default base" →
     "Fast-forwarding the run branch".
4. **"Issues with a non-default base", Scope** — "Base `main` (the default branch) → the usual
   rules." → "Base = the run branch → the usual rules; any other base (mixed bases, other
   repos, list mode) → the rules of this section." Its other bullets stay (End: step 2).
5. **Cleanup** ("Watching") — first action, at End and when the user stops the run: run branch
   not `main` → `epic-run-operator` `switch main` with update. Never delete the run branch.
6. **`watch_list_mode.md`** — "Back on `main` after a branch step" → "Back on the run branch
   (`main` in list mode) after a branch step"; "No restart after a fast-forward of `main`" →
   "… of the run branch".

## HOW

Run branch switches use the existing `epic-run-operator` `switch` operation (its hook already
allows `git_branch`); no new grant.

## ALGORITHM

```
members = in-repo sub-issues of the epic (linked + "Children in other repos" refs for this repo)
pool = open members, or all members if none open
bases = {trusted "### Base Branch" of each, else "main"}
run_branch = the one base if len(bases) == 1 else "main"
if run_branch != "main": status check -> operator switch <run_branch> update
cleanup: if run_branch != "main": operator switch main update
```

## DATA

Journal line `HH:MM | #<epic> | run branch <name> | <reason>`. No `run.toml` field (the
watcher rejects unknown keys); a resume works it out again.

## Precondition

A listed rule no longer exists in the file as described → write one line to
`pr_info/.blocked.txt` naming it and stop.

## TESTS

- No new tests (text only). `tests/icoder/test_repo_skills.py` must stay green.
- Slow / integration tests: none.
