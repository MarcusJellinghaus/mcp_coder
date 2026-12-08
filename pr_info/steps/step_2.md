# Step 2 — Update `docs/cli-reference.md` for the new waiting behaviour

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) for issue #1614. Edit only the `### check branch-status` section of `docs/cli-reference.md` so that it matches the code from step 1 and the issue's "Behaviour changes to accept". No code changes, no tests. Keep the writing terse. Commit once.

## Precondition

Step 1 is committed: `src/mcp_coder/cli/commands/check_branch_status.py` contains `_poll_ci` and no `_wait_for_ci_completion`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

`docs/cli-reference.md`, section `### check branch-status` (the bullet list, the **Failure conditions** paragraph, and a new short list).

## WHAT

1. **`--ci-timeout` bullet:** replace "polls CI every 15 seconds … Progress dots show in human mode" with:
   - it polls until CI finishes for the current HEAD, or until the timeout. A run older than local HEAD doesn't end the wait;
   - when the timeout passes it reports the current status;
   - human mode shows a start line and a "still waiting" line about every 60 s; `--llm-truncate` silences them;
   - a `Wait:` line in the report shows how long it waited;
   - it needs the branch on `origin`, otherwise the wait is skipped with a "Push branch…" recommendation.
2. **`--wait-for-pr` bullet:** add:
   - `--pr-timeout 0` exits 1 straight away;
   - exit 2 when the PR lookup fails or there is no local `origin/<branch>` ref (push first).
3. **Failure conditions:** replace "API errors … are treated as a graceful exit" with:
   - the waits tolerate up to 3 consecutive API errors, each logged as a warning;
   - after that, the exit code comes from the report: 2 when CI or the PR state can't be determined;
   - a repository with no CI configured still exits 0.
4. **New short list "Behaviour notes"**, from the issue:
   - stale runs keep the wait going;
   - `--ci-timeout` below 15 s still polls;
   - `--wait-for-pr` with an upstream that is not `origin/<same name>` → 2;
   - `--wait-for-pr` plus `--ci-timeout` collects the report twice;
   - Ctrl+C may wait for the current GitHub call;
   - the PR wait runs first, then the CI wait;
   - three consecutive PR-lookup errors end the PR wait early;
   - a transient lookup error with no PR found exits 1 before `--pr-timeout` runs out;
   - the per-poll `WARNING` lines ("CI poll error…" / "PR poll error…") still show under `--llm-truncate`.

## HOW / ALGORITHM / DATA

Not applicable (documentation only). Leave the examples block unchanged.

## Done when

- The section no longer mentions "Progress dots" or a "graceful exit" on API errors.
- One commit.
