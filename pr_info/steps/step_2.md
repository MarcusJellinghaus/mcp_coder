# Step 2 — split `tests/icoder/test_icoder_permission_wiring.py` (+ CI path, stale comments)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`) exactly. Pure move of the Integration section plus
the allowed edits listed below. Produce one commit.

## Precondition
Run `--collect-only -q -n 0 tests/icoder/test_icoder_permission_wiring.py`. If
the count is not 10, or `.github/workflows/ci.yml` no longer names
`tests/icoder/test_icoder_permission_wiring.py` in its `langchain-integration`
job, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- New: `tests/icoder/test_icoder_permission_wiring_langchain.py` (stays in
  `tests/icoder/`, not `ui/`, so the autouse `_no_store_session` applies)
- Modified: `tests/icoder/test_icoder_permission_wiring.py`
- Modified: `.github/workflows/ci.yml`, `vulture_whitelist.py`,
  `tests/llm/providers/langchain/approval_harness.py`

## WHAT
- New file:
  - module docstring = one short title line + the original's last paragraph
    (the ``langchain_integration``-marked tests ... continues past the deny);
  - imports: `from __future__ import annotations`, `from typing import Any`,
    `import pytest`, `from tests.langchain_doubles import make_scripted_chat_model`;
  - the `# Integration (real convert_... + interceptor path)` banner and both
    tests unchanged, each keeping `@pytest.mark.langchain_integration` and
    `@pytest.mark.asyncio`:
    `test_gateway_denies_never_call_through_real_convert`,
    `test_denied_call_keeps_history_paired_and_agent_continues`.
- Original keeps: docstring without that last paragraph, helpers, Wiring,
  Bypass guard — 8 tests. Remove the `make_scripted_chat_model` import.
- `.github/workflows/ci.yml` (`langchain-integration` job): replace
  `tests/icoder/test_icoder_permission_wiring.py` with
  `tests/icoder/test_icoder_permission_wiring_langchain.py`.
- `vulture_whitelist.py` — two separate edits, not find-and-replace:
  - `_FakeSession` comment: file name →
    `tests/icoder/test_icoder_permission_wiring_langchain.py`;
  - `_ScriptedModel` comment: `tests/icoder/test_icoder_permission_wiring.py`
    → `tests/langchain_doubles.py` and `_ScriptedModel` →
    `_ScriptedChatModel`. The five entries below it stay unchanged.
- `approval_harness.py` "Precedent for the whole shape" comment: file name →
  `tests/icoder/test_icoder_permission_wiring_langchain.py`.

## HOW
Hand move; remove unused imports (ruff `F401` fix), then format.

## ALGORITHM
```
create langchain file: docstring, 4 imports, Integration section
delete Integration section + docstring paragraph + import from original
swap CI path; fix 3 comments (names only)
format; verify
```

## DATA
Test counts: original 8 + langchain 2 = 10.

## Verification
- `--collect-only -q -n 0` on both files: 8 + 2.
- `markers=["langchain_integration"]` on the new file: both tests run offline.
- The CI command's collection
  (`tests/llm/providers/langchain/test_langchain_integration.py tests/icoder/test_icoder_permission_wiring_langchain.py -m langchain_integration --collect-only`)
  includes the 2 tests from the new file.
- `check_file_size(max_lines=650)` does not list either file.
- `run_vulture_check` passes (whitelist comments edited).
- Targeted unit tests pass; project checks per CLAUDE.md.
