# Step 11 — `jenkins_watch` note

Issue point 12. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_11.md`). Implement
> step 11 only: add one line to the `/jenkins_watch` row in `claude-code.md`. Run the
> project's checks, then make one commit.

## WHERE

`docs/repository-setup/claude-code.md` — "Meta" command table, `/jenkins_watch` row.

## WHAT

Append to the Purpose cell: "`init` does not deploy the `tools/jenkins_*` scripts." The
skill stays deployed (`/epic_run` builds on it).

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): note that init skips the jenkins scripts`
