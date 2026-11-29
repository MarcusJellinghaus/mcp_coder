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

Update existing tests asserting the changed levels or the five PR lines.
