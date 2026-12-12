# Step 1 — Split `test_langchain_verification.py`

Read `pr_info/steps/summary.md` first ("How to move", "Verification").

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement
> step 1 only: move the four `_provider_checks` helper test classes from
> `tests/llm/providers/langchain/test_langchain_verification.py` into a new
> `test_langchain_provider_checks_helpers.py`, unchanged, and fix the stale
> size sentence in `test_langchain_contract_rows.py`. Pure move — follow the
> summary's "How to move" rules. Verify with the collect-only counts and
> `check_file_size(max_lines=650)` as described, then run the project's checks.
> One commit.

## WHERE

- `tests/llm/providers/langchain/test_langchain_verification.py` (modify)
- `tests/llm/providers/langchain/test_langchain_provider_checks_helpers.py` (create)
- `tests/llm/providers/langchain/test_langchain_contract_rows.py` (docstring only)

## WHAT

Move these classes, unchanged and in this order (25 tests):

- `TestMaskApiKey`
- `TestCheckPackageInstalled`
- `TestListModelsForBackendErrors`
- `TestCheckModelListed`

Stay in the original (26 tests): `TestVerifyLangchain`,
`TestCheckMcpAdapterPackages`, `TestVerifyLangchainMcpSection`,
`TestInstallHints`, `TestModelCheckInVerify`, `TestModelCheckLabel`, and the
constant `_PROVIDER_CHECKS`.

If any class named above is missing, write one line to `pr_info/.blocked.txt`
and stop.

Do **not** put the classes into the existing `test_langchain_provider_checks.py`:
its autouse `_clear_env` empties `os.environ` and would silently change the
moved tests' setup.

## HOW

New file header:

```python
"""Tests for the ``_provider_checks`` helpers behind verify_langchain().

Kept apart from ``test_langchain_provider_checks.py``, whose autouse
``_clear_env`` fixture empties ``os.environ`` for every test in that module.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from mcp_coder.llm.providers.langchain._provider_checks import (
    _check_model_listed,
    _check_package_installed,
    _mask_api_key,
)
```

The new file does not need `_PROVIDER_CHECKS` (`TestListModelsForBackendErrors`
patches `mcp_coder.llm.providers.langchain._models.list_openai_models` directly).

Original file: delete the `_provider_checks` import block
(`_check_model_listed`, `_check_package_installed`, `_mask_api_key`). Keep the
module docstring, `from __future__ import annotations`, `MagicMock`/`patch`,
the `verification` imports and `_PROVIDER_CHECKS`.

`test_langchain_contract_rows.py` module docstring — replace only the stale size:

- before: ``that file is at 537 lines and this coverage``
- after: ``that file is already large and this coverage``

## ALGORITHM

```
count_before = collect-only(test_langchain_verification.py)
create new file with header above
cut the 4 classes from the original, paste them into the new file (same order)
remove the now-unused _provider_checks import from the original
fix the contract_rows docstring
assert collect-only(original) + collect-only(new) == count_before
```

## DATA

- Expected counts: 51 before → 26 (original) + 25 (new).
- Expected sizes: ~505 (original), ~265 (new). Both must be < 650; if not,
  write one line to `pr_info/.blocked.txt` and stop.

## Commit

`test(langchain): split provider-check helper tests out of test_langchain_verification`
