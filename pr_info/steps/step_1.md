# Step 1: `merge-pr` prints the issue number in its result line

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> TDD: update the tests first, then the code, docstrings, epilog and docs.
> Keep the change minimal. Run the project's checks, then make one commit.

## Goal

The success line becomes `merged PR #<pr> for issue #<N> into <base>`. The `merged PR #` prefix must stay:
`execute_merge_pr` derives exit 0 from it, and the agent and skill match on it.

## WHERE

- `tests/cli/commands/test_gh_tool_merge_pr.py`
- `src/mcp_coder/cli/commands/merge_pr.py`
- `src/mcp_coder/cli/gh_parsers.py`
- `docs/configuration/config.md`

## WHAT

### Tests first (`tests/cli/commands/test_gh_tool_merge_pr.py`)

There are two assertions, both with issue number 123 from `_args()` / `_repo_args()`:

- `TestHappyPath.test_merges` (≈ l.180)
- `TestRepo.test_merges_without_checkout` (≈ l.465)

Change each from:
```python
assert out == "merged PR #7 into main\n"
```
to:
```python
assert out == "merged PR #7 for issue #123 into main\n"
```

### Code (`src/mcp_coder/cli/commands/merge_pr.py`)

No signature changes. `_decide(target: Target, issue_number: int) -> str` already has the issue number.

- In `_decide`, the merged return becomes:
  ```python
  return f"merged PR #{number} for issue #{issue_number} into {pr['base_branch']}"
  ```
- Docstrings that quote the line → `merged PR #<pr> for issue #<N> into <base>`:
  - the module docstring (`merged PR #<pr> into <base>`);
  - `_decide` "Returns";
  - `execute_merge_pr` "Returns" (`merged PR #N into <base>` → `merged PR #N for issue #<issue> into <base>`).
- `return 0 if line.startswith("merged PR #") else 1` is unchanged.

### Epilog (`src/mcp_coder/cli/gh_parsers.py`, merge-pr parser)

```
  0  Merged - "merged PR #N for issue #<issue> into <base>" printed to stdout
```

### Docs (`docs/configuration/config.md`, merge-pr paragraph)

`One result line on stdout (\`merged PR #N into <base>\` or …)` becomes
`(\`merged PR #N for issue #<issue> into <base>\` or …)`.

## DATA

The stdout line is a `str`: `merged PR #<pr> for issue #<issue> into <base>` (exit 0) or `refused: <token>`
(exit 1). With `--repo` the issue part is also `#<N>`, the bare issue number.

## Done when

- Both tests expect the new line and pass.
- No remaining `merged PR #… into <base>` quote without `for issue` in `merge_pr.py`, `gh_parsers.py` or
  `config.md`.
- One commit.
