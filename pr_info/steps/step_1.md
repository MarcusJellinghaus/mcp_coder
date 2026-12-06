# Step 1 — `check_and_fix_ci(max_fix_attempts=...)`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the test first, then the implementation. Change only the files listed in
> this step. Run format, pylint, mypy, pytest (fast unit set, `-n auto`) and ruff;
> all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflow_steps/ci.py` — `check_and_fix_ci` (around lines 579–721)
- `tests/workflow_steps/test_ci_fix_loop.py` — new class `TestMaxFixAttempts`

## WHAT

```python
def check_and_fix_ci(
    project_dir: Path,
    branch: str,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    *,
    analysis_prompt_header: str = "CI Failure Analysis Prompt",
    fix_prompt_header: str = "CI Fix Prompt",
    session_dir_name: str = "implement_sessions",
    expected_sha: str | None = None,
    max_fix_attempts: int = CI_MAX_FIX_ATTEMPTS,
) -> bool:
```

## HOW

- Replace the three uses of `CI_MAX_FIX_ATTEMPTS` inside the function body with
  `max_fix_attempts`:
  - `for fix_attempt in range(max_fix_attempts):`
  - `f"CI fix attempt {fix_attempt + 1}/{max_fix_attempts} (sha: ...)"`
  - `f"CI still failing after {max_fix_attempts} fix attempts (sha: ...)"`
- Comment: `# Phase 2: Fix loop (bounded by max_fix_attempts)`.
- Docstring `Args:` entry: `max_fix_attempts: Upper bound on fix attempts. Defaults
  to CI_MAX_FIX_ATTEMPTS. Not validated; callers pass a value >= 1.`
- Docstring `Returns:` second line: `False if max_fix_attempts fix attempts are
  exhausted (exit 1 scenario)`.
- No validation of the value. No other caller changes. The `CI_MAX_FIX_ATTEMPTS`
  import stays (used as the default).

## ALGORITHM

Unchanged apart from the bound:
```
poll initial CI -> passed/None: return True
for attempt in range(max_fix_attempts):
    log "CI fix attempt {attempt+1}/{max_fix_attempts}"
    analyse + fix + push; wait for new run; passed/None: return True
log error "CI still failing after {max_fix_attempts} fix attempts"; return False
```

## DATA

Return value unchanged: `True` (CI passes, graceful exit, API error),
`False` (attempts exhausted).

## Test (write first)

In `tests/workflow_steps/test_ci_fix_loop.py`, add:

```python
class TestMaxFixAttempts:
    """An explicit max_fix_attempts bounds the loop and its log lines."""

    def test_bound_and_log_lines_follow_max(
        self, prompt_llm, monkeypatch, tmp_path, caplog
    ) -> None:
        monkeypatch.setattr(ci, "push_changes", MagicMock(return_value=False))
        with caplog.at_level(logging.DEBUG):
            result = ci.check_and_fix_ci(tmp_path, "feature", "claude", max_fix_attempts=2)
        assert result is False
        assert prompt_llm.call_count == 4  # analysis + fix per attempt
        # caplog.text contains "CI fix attempt 1/2", "CI fix attempt 2/2",
        # "CI still failing after 2 fix attempts"
```

Follow the existing `TestOtherPushFailure` pattern (same fixture, same
`push_changes` patch) and add `import logging` if needed. The default case needs
no new test: `TestOtherPushFailure`, `TestEmptyAnalysis` and
`tests/workflows/fix_ci/test_output_lines.py` already pin the
`CI_MAX_FIX_ATTEMPTS` bound and `1/{CI_MAX_FIX_ATTEMPTS}` output.

If the log lines are not visible in `caplog.text` at DEBUG level (custom `OUTPUT`
level or a non-propagating logger), assert on the records the same way
`tests/workflows/fix_ci/test_output_lines.py` does.

## Commit

`feat(ci): add max_fix_attempts to check_and_fix_ci`
