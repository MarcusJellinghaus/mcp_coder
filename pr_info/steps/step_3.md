# Step 3 — `SUPPORTED_PROVIDERS` to `mcp_coder/constants.py` (pure move)

## Goal
`cli/shared_args.py` (imported by every parser) takes `SUPPORTED_PROVIDERS` from `llm.types`; importing
anything under `mcp_coder.llm` runs `llm/__init__.py` → `llm.interface`. Move the constant to the bottom-layer
module `mcp_coder/constants.py`.

## WHERE
- `src/mcp_coder/llm/types.py` → `src/mcp_coder/constants.py`
- Users repointed: `src/mcp_coder/cli/shared_args.py`, `src/mcp_coder/cli/utils.py`,
  `src/mcp_coder/llm/interface.py`, `src/mcp_coder/llm/session/resolver.py`
- Tests: `tests/test_module_exports.py`, `tests/llm/test_types.py` → `tests/test_constants.py`

## WHAT
`SUPPORTED_PROVIDERS: frozenset[str] = frozenset({"claude", "langchain", "copilot"})` — unchanged value.

## HOW
- Use `move_symbol` (`src/mcp_coder/llm/types.py`, `["SUPPORTED_PROVIDERS"]`, `src/mcp_coder/constants.py`).
- Remove `"SUPPORTED_PROVIDERS"` from `llm.types.__all__` (no re-export).
- Every user imports `from mcp_coder.constants import SUPPORTED_PROVIDERS` (relative form per module style).
- `constants` is in the lowest layer of `.importlinter`, so `llm` and `cli` may import it.

## Tests (first)
- `tests/test_module_exports.py::test_llm_types_all_is_correct`: drop `"SUPPORTED_PROVIDERS"` from `expected`.
- Move the two `SUPPORTED_PROVIDERS` tests from `tests/llm/test_types.py` to `tests/test_constants.py`
  (create it if missing), importing from `mcp_coder.constants`.

## DATA
Unchanged.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only: move
> `SUPPORTED_PROVIDERS` from `mcp_coder.llm.types` to `mcp_coder.constants` with the `move_symbol` tool,
> repoint every user, remove it from `llm.types.__all__`, and move its tests. Pure move per
> `.claude/knowledge_base/refactoring_principles.md`. If an architecture check (import contracts / tach)
> rejects the new `llm → constants` or `cli → constants` import and no existing rule covers it, write one
> line to `pr_info/.blocked.txt` and stop.
