# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

`pr_info/steps/step_1.md:48` — high — The plan narrows the whole "Issues with a non-default base" section to cover only issues whose base differs from the run branch. That also turns off two bullets in the main epic-branch case, where they are still needed: "Close after the merge" (handle `merge-pr`'s `close it by hand` warning) and "Merged but still open" (tell the user to close #N by hand). Both are about GitHub only closing issues on merges into the default branch, so they still apply when a merge goes into the epic branch. Fix: narrow only the local-update, analysis-round (`origin/<base>`) and End bullets. Keep the close bullets for any base other than `main`, and keep the references to them in "Per sub-issue" (01b→02 note) and "Merged blocker still open" working.
`pr_info/steps/summary.md:21` — high — Same problem in the summary: "it applies when an issue's base differs from the run branch" drops the close-after-merge handling for merges into the epic branch.
`pr_info/steps/step_1.md:26` — medium — "Members in this repo = the epic's linked sub-issues … plus `## Children in other repos` refs naming this repo" is wrong in two cases. When the epic is in another repo (`--repo`, run folder `epic_run_<owner>_<repo>_<N>`), its linked sub-issues are not in this repo. Linked sub-issues can also sit in other configured repos (watch-contract "Members"). The issue says "all open sub-issues" means those in this repository: filter linked sub-issues by repo, and say which repo `github_issue_view` reads them from.
`pr_info/steps/step_1.md:65` — medium — The ALGORITHM line (`members = in-repo sub-issues of the epic (linked + …)`) has the same gap. It should filter both sources by this repo, not assume the epic's own repo is the checkout's.
`pr_info/steps/step_2.md:37` — medium — Step 2 removes the End line "final PR from the feature branch to `main` is still open" for the run-branch case. The new End bullet only covers "none held". So a run that ends on the epic branch with held sub-issues gets neither the close-epic offer nor the final-PR offer, and no line saying the final PR is still open. Add that line for the held case.
`pr_info/steps/step_3.md:31` — medium — TESTS does not match the other steps. Step 3 edits `.claude/skills/epic_run/SKILL.md`, like steps 1 and 2, but does not name `tests/icoder/test_repo_skills.py`. The LLM prompt says "run … the tests named below", so no existing test is run for this step.
`pr_info/steps/step_5.md:48` — medium — TESTS does not match the step. Step 5 edits `.claude/skills/issue_analyse_supervisor/SKILL.md` but does not name `tests/icoder/test_repo_skills.py`, which covers repo skills. The prompt's "tests named below" then names none.
`pr_info/steps/step_4.md:25` — low — "In a scoped follow-up round the search for same-kind cases may go beyond the changed sections" is not clearly part of the bullet text. It also conflicts with the existing "Scoped follow-up round" delta ("check claims only in those sections … overrides"). Put it in the bullet and name the override explicitly.
`pr_info/steps/step_3.md:15` — low — Step 3 is a one-bullet edit to the same file as steps 1 and 2. Planning principles say to merge tiny steps, so fold it into step 1 or 2.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (~line 48), narrow only the local-update, analysis-round (`origin/<base>`) and End bullets of the "Issues with a non-default base" section to issues whose base differs from the run branch. Keep the "Close after the merge" (handle merge-pr's `close it by hand` warning) and "Merged but still open" (tell the user to close #N by hand) bullets active for any base other than `main`, including merges into the epic branch. Keep the references to them in "Per sub-issue" (01b→02 note) and "Merged blocker still open" working.
- In pr_info/steps/summary.md (~line 21), reword the scope statement to match: the local-update, analysis-round and End handling applies when an issue's base differs from the run branch, and the close-after-merge handling applies to any base other than `main`, including the epic branch.
- In pr_info/steps/step_1.md (~line 26), define members in this repo as the epic's linked sub-issues filtered to this repository, plus `## Children in other repos` refs that name this repository. Cover the case where the epic is in another repo (`--repo`, run folder `epic_run_<owner>_<repo>_<N>`) and linked sub-issues that sit in other configured repos. State which repo `github_issue_view` reads the epic and its sub-issues from.
- In pr_info/steps/step_1.md ALGORITHM (~line 65), change the `members = ...` line to filter both sources (linked sub-issues and `## Children in other repos` refs) to this repository, without assuming the epic's repo is the checkout's repo.
- In pr_info/steps/step_2.md (~line 37), add an End line for a run that ends on the epic branch with held sub-issues: say that the final PR from the feature branch to `main` is still open. The existing new bullet covers only the "none held" case.
- In pr_info/steps/step_3.md TESTS (~line 31), name `tests/icoder/test_repo_skills.py`, as steps 1 and 2 do.
- In pr_info/steps/step_5.md TESTS (~line 48), name `tests/icoder/test_repo_skills.py`.
- In pr_info/steps/step_4.md (~line 25), put the sentence "In a scoped follow-up round the search for same-kind cases may go beyond the changed sections" inside the bullet text. Say explicitly that it overrides the existing "Scoped follow-up round" rule ("check claims only in those sections") for this search.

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
