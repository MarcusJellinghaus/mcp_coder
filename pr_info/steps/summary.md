# Summary — #1770: split large test files in `tests/icoder` (5 files)

Part of epic #1629. Five test files in `tests/icoder` are 659–731 lines; every
resulting file must end well below 650 lines. Tests only — no source change.

Rules: `.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md`, cross-cutting traps in #1629.
Pure move of whole functions/classes/sections. Allowed extra edits: imports,
splitting module docstrings, the three helper modules below, the CI path swap
and the three stale-comment edits (step 2).

## Architectural / design changes

None to `src/`. Test layout only:

- Each oversized test file is split **by the area its tests cover** into a
  prefixed sibling file in the same folder (`test_x.py` + `test_x_<area>.py`),
  so conftest fixtures (`tests/icoder/conftest.py` autouse `_no_store_session`,
  `tests/icoder/ui/conftest.py` `make_icoder_app(runtime_info=...)`) keep
  applying unchanged.
- Helpers needed by both halves of a split move to a private, non-collected
  helper module named `_<topic>_helpers.py` (precedent:
  `tests/icoder/_app_pilot_approval_helpers.py`), imported as
  `from tests.icoder[.ui]._<topic>_helpers import ...`.
- Module-level `pytestmark = pytest.mark.textual_integration` is copied into the
  new `ui/` test files; per-test markers move with their test.
- No new tach modules or import-linter contracts: `tests` is one tach module.

## Method (KISS)

- Move by hand (whole top-level statements incl. section-header comments);
  `move_symbol` would leave comments behind and qualify call sites.
- New test file = original import block copied verbatim + helper imports +
  moved code. Then remove unused imports in both files (ruff `F401` fix does
  this mechanically) and format.
- Verify per step: `--collect-only -q -n 0` test count of original + new file
  equals the original count, the file-size check at 650 lines, and the
  targeted tests (with the integration marker the file needs).
- Compact diff per step (`mcp__mcp-workspace__git` `diff`, compact rendering):
  confirm it shows only moves, imports and the allowed edits (issue acceptance
  criterion).
- Extra checks: step 2 also runs `run_vulture_check` (it edits
  `vulture_whitelist.py`); step 5, the last step, also runs
  `run_lint_imports_check` and `run_tach_check` once for the PR, covering all
  new `tests.icoder[.ui]._*_helpers` modules.

## Files

### Created
| File | Content |
|------|---------|
| `tests/icoder/_permissions_resolver_helpers.py` | `_rule` |
| `tests/icoder/test_permissions_resolver_frame.py` | Step 4 frame section (17 tests) + `_matcher` |
| `tests/icoder/test_icoder_permission_wiring_langchain.py` | Integration section (2 tests) |
| `tests/icoder/test_app_core_token_usage.py` | token and cache usage tests (8) |
| `tests/icoder/ui/_output_log_helpers.py` | `_make_tool_unit`, `_make_turn_unit`, `_RegistryApp` |
| `tests/icoder/ui/test_output_log_tiers.py` | tier toggle / rebuild tests (11) + `_make_user_input_unit` |
| `tests/icoder/ui/_branch_info_helpers.py` | `_make_branch_info`, `_branch_zone`, `_make_runtime_info` |
| `tests/icoder/ui/test_app_branch_info_pr_fetch.py` | PR-fetch race / stale-worker tests (8) |

### Modified
| File | Change |
|------|--------|
| `tests/icoder/test_permissions_resolver.py` | frame section and helpers removed; imports `_rule` |
| `tests/icoder/test_icoder_permission_wiring.py` | Integration section + its docstring paragraph removed |
| `tests/icoder/test_app_core.py` | token-usage tests removed |
| `tests/icoder/ui/test_output_log.py` | helpers + tier section removed; imports helpers |
| `tests/icoder/ui/test_app_branch_info.py` | helpers + 8 PR-fetch tests removed; imports helpers |
| `.github/workflows/ci.yml` | `langchain-integration` job path → new langchain file |
| `vulture_whitelist.py` | `_FakeSession` comment file name; `_ScriptedModel` comment class + file name |
| `tests/llm/providers/langchain/approval_harness.py` | "Precedent" comment file name |

### Untouched on purpose
`tests/icoder/ui/test_output_log_clicks.py` (its duplicate helpers stay —
de-duplication is not a move).

## Steps (one commit each, independent of each other)

1. `test_permissions_resolver.py` → `_frame` + `_permissions_resolver_helpers.py`
2. `test_icoder_permission_wiring.py` → `_langchain` + CI path + stale comments
3. `test_app_core.py` → `_token_usage`
4. `ui/test_output_log.py` → `_tiers` + `ui/_output_log_helpers.py`
5. `ui/test_app_branch_info.py` → `_pr_fetch` + `ui/_branch_info_helpers.py`

TDD note: this is a pure move — no new tests or behaviour. The moved tests are
the tests; "no test lost" is proven by the collect-only counts.
