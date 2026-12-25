# Step 2 — `/epic_run` offers the final PR

## LLM prompt

Read `pr_info/steps/summary.md` (design change 2, "Decision taken") and this file. Step 1 is
done: `SKILL.md` defines the run branch. Implement step 2 only: edit the End rules of
`.claude/skills/epic_run/SKILL.md` and step 4 of "Epic Branches" in
`docs/repository-setup/github.md`. Do not touch frontmatter (no `git rebase` grant). Run the
project's checks and the tests named below, then commit (one commit).

## WHERE

- `.claude/skills/epic_run/SKILL.md` — "Per sub-issue", **End** bullet; "Issues with a
  non-default base", **End** bullet
- `docs/repository-setup/github.md` — "Epic Branches", step 4

## WHAT

No code. Text edits:

1. **End** (`RESULT: done <epic>`) → report, listing the held sub-issues, then:
   - run branch `main` → offer to close the epic as today (only when none are held and no
     member has a non-default base);
   - run branch not `main`, none held → offer "open the final PR <run branch> → main? yes / no".
     Yes:
     1. follow the `rebase` skill with base `main`: skip its base detection and confirmation
        (detection can't find `main` for an epic branch); it runs the checks and pushes;
        its stops apply; its permission prompts are expected;
     2. `github_pr_create(title=…, base="main", head=<run branch>, body=…)`; body:
        `Closes #<epic>` plus `Closes #N` for each sub-issue of this repo still open. The run
        has members in other repos → leave out `Closes #<epic>` (only the last final PR names
        the epic, `docs/repository-setup/github.md` in the mcp-coder repository, "Epic
        Branches"; keep the qualifier on the same line as the path, as for
        `watch-contract.md`). Not `mcp-coder create-pr`;
     3. report the PR URL; never merge it — the user reviews it;
   - run branch not `main`, some held → no offer (neither close-epic nor final PR); one line:
     the final PR from the feature branch (<run branch>) to `main` is still open and closes
     the epic, once the held sub-issues are done;
   - each other repo with members → one line: its final PR is still open (and, without
     `Closes #<epic>` here, that the last final PR names the epic);
   - then clean up ("Watching"; it switches back to `main`).
2. **"Issues with a non-default base", End** — limit it to a member whose base is not the run
   branch; drop "`/epic_run` neither creates that PR nor closes the epic" for the run branch
   case (keep it for the other case).
3. **`github.md` step 4** — "Finish by opening the epic-to-main PR: `/epic_run` offers it at the
   end of a run on the epic branch (rebase onto `main`, checks, PR); otherwise open it
   manually — `mcp-coder create-pr` does not apply …" (rest of the step unchanged). Step 5's
   rule stays.

## HOW

`github_pr_create` and the rebase's push tools are not in the skill's `allowed-tools`: they
prompt, which is wanted (the user agrees to the offer anyway).

## ALGORITHM

```
if run_branch == "main": today's close-epic offer
elif no held: ask; yes -> rebase(base="main") -> github_pr_create(base="main", head=run_branch, body)
body = (["Closes #<epic>"] if no other-repo members else []) + open in-repo sub-issues
one line per other repo
cleanup
```

## DATA

PR body lines `Closes #<N>`.

## Precondition

The End bullets or `github.md` step 4 differ from the text described → write one line to
`pr_info/.blocked.txt` naming it and stop.

## TESTS

- No new tests (text only). `tests/icoder/test_repo_skills.py` (`test_epic_run_grants`) and
  `tests/cli/commands/test_init_deployed_paths.py` must stay green.
- Slow / integration tests: none.
