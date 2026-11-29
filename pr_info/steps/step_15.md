# Step 15: `create-pr` — line levels, PR lines, phase B CI at OUTPUT

## LLM prompt

Read `pr_info/steps/summary.md` (section "No duplicates"), then implement
`pr_info/steps/step_15.md`. Tests first (extend
`tests/workflows/create_pr/test_output_lines.py`), then the code. Run the
checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/create_pr/core.py`
- `src/mcp_coder/workflows/create_pr/post_creation.py`

## HOW

Move from OUTPUT to INFO (`logger.info`), text unchanged:
`Starting create PR workflow...`, `Using project directory: …`,
`Branch linked to issue #N`, `Committing cleanup changes...`,
`Cleanup committed: …`, both `No cleanup changes to commit…` variants,
`Commits pushed successfully`, `Assigned PR #N to <user>` (in
`_add_pr_assignee_best_effort`), `PR mergeable_state: …` (`post_creation.py`).

The five `PR Number/URL/Title/Base Branch/Head Branch` OUTPUT lines become two:

```python
logger.log(OUTPUT, "PR #%s: %s", pr_number, pr_title)
logger.log(OUTPUT, "PR URL: %s (%s → %s)", pr_url, current_branch, base_branch)
```

Phase B (`post_creation._check_mergeability_and_ci`):
- `CI_API_ERROR: could not create CI manager (%s)` → OUTPUT;
- `_poll_for_ci_completion(ci_manager, branch, expected_sha=expected_sha, log_level=OUTPUT)`.

Stay at OUTPUT: `New commits were pushed; refreshing PR description`,
`Post-creation outcome: … (label not updated)`, `Rebase result: …`,
`PR still has merge conflicts after rebase; …`, `Create PR workflow completed with warnings`.

## ALGORITHM

None.

## DATA

Unchanged.

## Tests

- New-PR run: none of the moved lines at OUTPUT (all at INFO); exactly the two
  PR lines at OUTPUT.
- Phase B with CI passing → `CI_PASSED…` at OUTPUT; CI manager creation failing →
  `CI_API_ERROR: could not create CI manager…` at OUTPUT.
- Auto-merge polls (`workflow_steps/merge.py`) still log their CI results at INFO
  (one test via `run_auto_merge` mocks, or assert `merge.py` calls without
  `log_level`).

- **Exact OUTPUT set** (`test_create_pr_output_line_set`, in
  `tests/workflows/create_pr/test_output_lines.py`): new-PR run, branch not
  behind its base (no rebase), `update_issue_labels=True` with a linked issue
  (`IssueManager` mocked, `apply_final_label` real), `auto_merge=False`, phase B
  mergeable state `clean` and a **CI failure** (`_poll_for_ci_completion`
  driven through a mocked `CIResultsManager` returning a `failure` run, so the
  final label is `failing_ci`). With `caplog.set_level(OUTPUT)`, the list of
  `r.getMessage()` for `r.levelno == OUTPUT`, in order, equals exactly:

  ```
  PR creation step 1/5: Checking prerequisites...
  PR creation step 2/5: Generating PR summary...
  PR creation step 3/5: Cleaning up repository...
  PR creation step 4/5: Pushing commits...
  PR creation step 5/5: Creating pull request...
  PR #<n>: <title>
  PR URL: <url> (<head> → <base>)
  PR creation: post-creation checks
  CI run completed with conclusion: failure (sha: <sha7>)
  Successfully updated issue #<issue> label: <pr creating> → <failing ci>
  Create PR workflow completed successfully!
  ```

  Equality checks the no-duplicates rule: none of the lines moved to INFO,
  no `Updating GitHub issue label...` / `✓ Issue label updated` line, one CI
  result line. The lines matching `SECTION_PATTERN` are exactly the six
  `PR creation…: ` start lines; every other line matches nothing.

Update existing tests asserting the changed levels or the five PR lines.
