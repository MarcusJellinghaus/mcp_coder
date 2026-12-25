# Step 6 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only.
Steps 1–5 are done. Docs only; keep the edits short and in each file's style. One commit.

## WHERE / WHAT

- `docs/processes-prompts/processes/71-pr-follow-up.md`
  - Flow chart under `status-72`: add `PR merged meanwhile → status-99:merged`; note that a
    `dirty` PR after an ok rebase gets one second round before `status-74`; the `no open PR`
    line stays `status-74` only when no merged PR is found.
  - Paragraph after "Actor" (`fix-conflict runs a git-only rebase ...`): one sentence each on the
    second round, the merged end, and the check-problem verdicts.
  - Failure-exits row `status-74`: still `dirty` after the second round, no open and no merged PR
    found, `unknown` after a failed rebase, or the LLM rebase stopped because the checks could
    not run or still fail (branch reset).
- `docs/cli-reference.md`, section `fix-conflict`, outcome list:
  - `dirty` after an ok rebase and push → one more round (rebase, checks, push), then the verdict
    again;
  - no open PR and a merged PR found by head commit → `status-99:merged`, exit 0, no auto-merge;
    no issue number in the branch name → warning, no label, exit 0;
  - status-74 bullet: still `dirty` after the second round, no open and no merged PR, `unknown`
    after a failed rebase or push; when the checks could not run or still fail, the verdict says
    so.
  - Check the "Exit codes" line above the section still holds (0 for `status-99`).
- `docs/getting-started/label-setup.md`:
  - `status-74` row: add "checks could not run or still fail after the LLM rebase"; "no open PR"
    becomes "no open or merged PR".
  - `status-99` row: also set by `fix-conflict` when the PR was merged during its run.
- `docs/processes-prompts/claude_cheat_sheet.md`:
  - `status-74` row: same meaning as above, short.
  - Sentence below the table: `status-99:merged` is also set by `fix-conflict` when it finds the
    PR already merged.

## HOW / ALGORITHM / DATA

none

## TESTS

- No new tests. Run docs tests if any read these files (e.g. `tests/docs/`); fix expectations
  that pin old text.
- Integration tests: none.
