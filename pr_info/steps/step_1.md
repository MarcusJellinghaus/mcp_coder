# Step 1 — Shim export of `get_rate_limit_status` / `RateLimitStatus`

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
Implement step 1 only, test first. Run format, pylint, pytest (fast unit set,
`-n auto`), mypy and lint-imports; all must pass. This step is one commit.

## Precondition

`mcp_workspace.github_operations` must export `get_rate_limit_status` and
`RateLimitStatus` in the project `.venv` (check with
`mcp__mcp-tools-py__get_library_source("mcp_workspace.github_operations.rate_limit_status")`).
If it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py`
- `tests/test_mcp_workspace_github_exports.py`

## WHAT

Re-export (upstream `mcp_workspace.github_operations`):

```python
class RateLimitStatus(NamedTuple):  # upstream
    limit: int
    remaining: int
    used: int
    reset_at: datetime     # UTC-aware
    observed_at: datetime  # UTC-aware

def get_rate_limit_status(api_host: str = "api.github.com") -> Mapping[str, RateLimitStatus]: ...
```

## HOW

- Add both names to the existing `from mcp_workspace.github_operations import (...)`
  block (alphabetical order as the block has).
- Add both to `__all__` under the `# Rate limits` comment.

## Tests (write first)

```python
@pytest.mark.parametrize("name", ["get_rate_limit_status", "RateLimitStatus"])
def test_rate_limit_status_names_exported(name: str) -> None:
    assert hasattr(shim, name)
    assert name in shim.__all__
```

## DATA

None beyond the re-exported names.
