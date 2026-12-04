# Step 2 — Strip prepared commit messages

See `pr_info/steps/summary.md` for context. Requires step 1.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement step 2 only, test first. Add the tests to
> `tests/workflow_steps/test_commit.py` and
> `tests/workflows/implement/test_finalisation.py`, then apply
> `strip_claude_footers` to the prepared `.commit_message.txt` in `commit_changes`
> and `run_finalisation`. Don't add new fallback logic; the existing chains
> handle an empty result. Run pylint, mypy and pytest and fix all issues.

## WHERE

- `src/mcp_coder/workflow_steps/commit.py` (`commit_changes`)
- `src/mcp_coder/workflows/implement/finalisation.py` (`run_finalisation`)
- `tests/workflow_steps/test_commit.py` (class `TestCommitChanges`)
- `tests/workflows/implement/test_finalisation.py` (class `TestRunFinalisation`)

## WHAT

No signature changes. Each production file gets one changed line and one
extended import.

## HOW

**`commit.py`**
- Import: add `strip_claude_footers` to the existing
  `from mcp_coder.workflow_utils.commit_operations import (...)`.
- In the `if file_content:` block:
  ```python
  commit_message = strip_claude_footers(
      parse_llm_commit_response(file_content)[0]
  )
  if commit_message:
      logger.info("Using prepared commit message from file")
  ```
- An empty result falls into the existing `if not commit_message:` path:
  LLM generation, then `FALLBACK_COMMIT_MESSAGE`.

**`finalisation.py`**
- Import: change it to
  `from mcp_coder.workflow_utils.commit_operations import generate_commit_message_with_llm, strip_claude_footers`.
- Level 1:
  ```python
  commit_message = strip_claude_footers(
      commit_msg_path.read_text(encoding="utf-8").strip()
  )
  ```
- Keep the `.strip()`: the helper only trims at the end.
- Don't call `parse_llm_commit_response` here. It would flatten indentation.

## ALGORITHM

```
read file -> strip() -> (commit.py: parse_llm_commit_response) -> strip_claude_footers
if result empty -> existing fallback chain (LLM -> static default)
```

## DATA

- `commit_changes` still returns `bool`.
- `run_finalisation` still returns `bool`.

## Tests (write first)

Follow the patterns of `test_commit_changes_uses_file_when_present` and
`test_run_finalisation_commits_and_pushes_when_changes_exist`.

**`test_commit.py`**
1. `test_commit_changes_strips_trailers_from_file`
   - File: `"feat: prepared\n\nBody.\n\nCo-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_abc"`.
   - Assert `commit_all_changes` gets `"feat: prepared\n\nBody."`.
   - Assert the LLM is not called.
2. `test_commit_changes_all_trailer_file_falls_back_to_llm`
   - File: `"Co-Authored-By: Claude <noreply@anthropic.com>"`.
   - The mocked LLM returns `(True, "feat: llm message", None)`.
   - Assert the LLM is called once.
   - Assert the commit uses `"feat: llm message"`.

**`test_finalisation.py`**
1. `test_run_finalisation_strips_trailers_from_file`
   - File: `"feat: done\n\n  - indented item\n\nCo-Authored-By: Claude <noreply@anthropic.com>"`.
   - Assert `commit_all_changes` is called with
     `("feat: done\n\n  - indented item", tmp_path)`. The indentation is kept.
2. `test_run_finalisation_all_trailer_file_falls_back_to_llm`
   - File: `"Claude-Session: https://claude.ai/code/session_abc"`.
   - Patch `generate_commit_message_with_llm` to return `(True, "LLM msg", None)`.
   - Assert the commit uses `"LLM msg"`.
   - Assert the file is deleted.
