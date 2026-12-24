# Step 2: user docs for the close after a non-default merge

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`):
update the four docs below so they describe the close from step 1. Docs only, no code.
Keep edits short and in each file's existing style. One commit.

## WHERE

- `docs/repository-setup/github.md`
- `docs/configuration/config.md`
- `docs/processes-prompts/processes/10-pr-merge.md`
- `docs/cli-reference.md`

## WHAT

Size limit: CI runs `mcp-coder check file-size --max-lines 750`.
`docs/repository-setup/github.md` (746 lines) and `docs/cli-reference.md` (745 lines)
are close to it. Fit the new Epic Branches rules (blocked by the epic, dropped epic,
multi-repo) into the existing numbered items 3–5 and the permission/token changes into
the existing table row and paragraph; add the `merge-pr` sentence to an existing
paragraph of its section. No new paragraphs, items or rows.

1. `docs/repository-setup/github.md`
   - Permission table, **Issues** row: add "closing the issues of a PR merged into a
     non-default branch and the comment on each (`merge_check.py`: auto-merge, the hub's
     Merge actions, `gh-tool merge-pr`)".
   - Token paragraph on `/epic_run` merges in sibling repos (`gh-tool merge-pr --repo`):
     add Issues write to the list of permissions those repos need.
   - **Epic Branches**:
     - step 3: a sub-PR merged by mcp-coder (auto-merge, hub, `merge-pr`) into the epic
       branch closes its sub-issue with a comment, which releases the issues it blocks;
       after a merge on GitHub's own button or a failed close (log warning), close it by hand.
     - step 4: the final epic-to-main PR names the epic with `Closes #<epic>` plus any
       sub-issue still open (replaces "must list every sub-issue").
     - multi-repo epics (step 5): one feature branch and one final PR per repo; only the
       last final PR names the epic, the others name only their repo's sub-issues that are
       still open — the epic stays open until every repo's part is on `main`.
     - new rule: issues outside the epic that need its work are blocked by the epic, never
       by a sub-issue.
     - epic dropped before it reaches `main`: reopen its closed sub-issues by hand.
2. `docs/configuration/config.md`, `#### Auto-merge`: after a successful merge into a
   non-default branch, auto-merge, the hub and `merge-pr` close the issues the PR body
   names with a closing keyword and comment on each, regardless of `update_issue_labels`
   / `post_issue_comments`; a failed close is a log warning (`close it by hand`), never a
   failed merge. In the `merge-pr` paragraph ("writes no labels"): still no labels, but
   it closes and comments in that case.
3. `docs/processes-prompts/processes/10-pr-merge.md` ("GitHub closes the linked issue
   automatically"): only for a merge into the default branch; for a non-default base,
   mcp-coder's merges close the issue; a merge on GitHub's button needs a close by hand.
4. `docs/cli-reference.md`, `### gh-tool merge-pr`: one sentence — after a merge into a
   non-default branch it closes and comments on the PR's issues (needs Issues write);
   output line and exit codes unchanged.

## HOW / ALGORITHM / DATA

No code. Wording must match step 1: fixed phrase `close it by hand`; same repository only;
the merged label stays with the callers.

## TESTS

None new. `tests/docs/test_cli_reference.py` must still pass (no flag changes).
`check_file_size` (max 750 lines) must pass for `docs/repository-setup/github.md` and
`docs/cli-reference.md`.
Slow / integration tests exercising this step: none.
