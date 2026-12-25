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
   **Run branch**: "this repo" = the checkout's git remote. Members in this repo = the epic's
   linked sub-issues (`github_subissue_list`, open and closed; `reference_name` when the
   epic is in another repo) whose repository is this repo, plus the `owner/repo#N` refs under
   the epic's `## Children in other repos` that name this repo. Linked sub-issues in other
   configured repos are left out. The epic in another repo (`--repo`, run folder
   `epic_run_<owner>_<repo>_<N>`) → its linked sub-issues count only where they sit in this
   repo; often only the `## Children in other repos` refs remain; none at all → run branch
   `main`. Read the epic with `reference_name` for its repo (as in "Trust check"); read each
   member's `### Base Branch` with `github_issue_view` on this repo (no `reference_name`).
   Work out the run branch (definition above). Not `main` → the `git status --branch` check of "Updating the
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
4. **"Issues with a non-default base", Scope** — split it by bullet, not for the whole section:
   - "After a merge into it" (no local update) and "Every analysis round" (`git fetch`,
     `origin/<base>` in the launch prompt) → only for an issue whose base is not the run
     branch (mixed bases, other repos, list mode). Base = the run branch → the usual rules
     (local update, analysis reads the checkout). "End" → the same split (step 2).
   - "Close after the merge" (`close it by hand` → one line, journal, no stop) and "Merged but
     still open" ("close #N by hand") → unchanged: any base other than `main`, merges into
     the epic branch (the run branch) included.
   - Reword "Scope" to say this: "Base `main` → the usual rules. The local-update and
     analysis-round bullets, and End, apply when the base is not the run branch; the close
     bullets apply to any base other than `main`."
   - The references to this section in "Per sub-issue" (01b→02 note: such blockers are
     normally closed after the merge) and in "Merged blocker still open" (stops and
     `watch_list_mode.md`) stay as they are: they point to the close bullets, which still
     apply.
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
this_repo = checkout's git remote          # the epic may live in another repo
linked = subissue_list(epic, reference_name=epic_repo if epic_repo != this_repo)
members = [s for s in linked if s.repo == this_repo]
        + [r for r in children_in_other_repos_refs(epic) if r.repo == this_repo]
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

- No new tests (text only). `tests/icoder/test_repo_skills.py` and
  `tests/cli/commands/test_init_deployed_paths.py` must stay green.
- Slow / integration tests: none.
