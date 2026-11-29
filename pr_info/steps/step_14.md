# Step 14: `create-pr` — labels, start lines, end line on auto-merge

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_14.md`.
Tests first (`tests/workflows/create_pr/test_output_lines.py`), then the code.
`pre_creation.py` must not import `create_pr.core`. Run the checks listed in
the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/create_pr/helpers.py` — `PR_CREATION_LABEL`
- `src/mcp_coder/workflows/create_pr/core.py`
- `src/mcp_coder/workflows/create_pr/pre_creation.py`
- `src/mcp_coder/workflows/create_pr/post_creation.py`
- New test: `tests/workflows/create_pr/test_output_lines.py`

## WHAT

```python
# helpers.py
PR_CREATION_LABEL = "PR creation"
```

## HOW

- `core.py`:
  - `Step n/5: …` lines (1, 2, 5 in `phase_a`; 3, 4 in `_cleanup_commit_push`)
    → `"%s step n/5: …", PR_CREATION_LABEL`.
  - Cleanup commit message: `f"{PR_CREATION_LABEL}: remove pr_info/"`.
  - Resume line: `"%s: PR #%s already exists - resuming at post-creation checks",
    PR_CREATION_LABEL, number`.
  - `phase_b`: first statement
    `logger.log(OUTPUT, "%s: post-creation checks", PR_CREATION_LABEL)`, before
    the branch lookup (so the unknown-branch early return prints it too).
- `pre_creation._rebase_if_needed`: `Branch is behind origin/%s; rebasing...` →
  `"%s: rebase onto origin/%s", PR_CREATION_LABEL, base`.
- `post_creation.run_post_creation`, auto-merge path:

  ```python
  rc = finish_auto_merge(...)
  if rc == 0:
      logger.log(OUTPUT, "Create PR workflow completed successfully!")
  return rc
  ```

  Not inside `finish_auto_merge` (shared with fix-ci / fix-conflict).

## ALGORITHM

None.

## DATA

Exit codes unchanged.

## Tests (`tests/workflows/create_pr/test_output_lines.py`)

Reuse the mocks of the existing create-pr tests.

- New-PR run → `PR creation step 1/5: …` … `PR creation step 5/5: …` and
  `PR creation: post-creation checks`, all matching `SECTION_PATTERN`; end line
  `Create PR workflow completed successfully!` does not match.
- Resume run (open PR found) → both `PR creation: PR #N already exists - resuming…`
  and `PR creation: post-creation checks`.
- Behind base → `PR creation: rebase onto origin/main`.
- Auto-merge path with `finish_auto_merge` → 0 logs the end line; → 1 does not.
- Unknown branch in phase B → `PR creation: post-creation checks` still logged.

The exact-set OUTPUT test for create-pr (phase-B CI failure) is added in
step 15, once the moved lines are at INFO and phase B's CI polls are at OUTPUT.

Update existing tests asserting `Step n/5:` or `Branch is behind` messages.
