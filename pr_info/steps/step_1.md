# Step 1 — split `tests/icoder/test_permissions_resolver.py`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) exactly. Pure move: copy whole top-level
statements (including section-header comments) unchanged; the only other edits
are imports and splitting the module docstring. Produce one commit.

## Precondition
Run `--collect-only -q -n 0 tests/icoder/test_permissions_resolver.py`. If the
count is not 46, or the file has no `# Step 4 — frame semantics` section
banner, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- New: `tests/icoder/_permissions_resolver_helpers.py`
- New: `tests/icoder/test_permissions_resolver_frame.py`
- Modified: `tests/icoder/test_permissions_resolver.py`

## WHAT
- `_permissions_resolver_helpers.py`: one-line module docstring, then
  `from __future__ import annotations`, `from mcp_coder.icoder.permissions import Matcher, Policy, Rule`,
  and `_rule(server: str, tool: str, policy: Policy, layer: str, *, origin: Rule | None = None) -> Rule`
  moved unchanged. Do not merge with the same-named `_rule` in
  `test_permissions_gateway.py` / `test_approval_wiring.py`.
- `test_permissions_resolver_frame.py`:
  - module docstring = the Step 4 sentences of the original docstring
    (frame-first branch: models A/B/C, intra-frame deny>allow,
    elevation-over-never with ``lifted_never``, frame x degrade /
    degrade x sandbox);
  - `_matcher(server: str, tool: str) -> Matcher` moved unchanged;
  - the whole block from the `# Step 4 — frame semantics` banner down to (not
    including) the `# Step 5 — the ``runtime`` layer ...` banner: 17 tests,
    including `test_frame_none_is_config_only_regression` and
    `test_degrade_forces_ask_when_frame_is_none`.
- `test_permissions_resolver.py` keeps: the Step 3 docstring text (plus the
  ``args`` sentence), the config-path tests, the Step 5 section and the
  cross-layer personal-bit section — 29 tests.
- Original docstring title `Tests for the iCoder permission resolver (Steps 3 & 4, TDD).`:
  the Step 4 tests move out, so change `(Steps 3 & 4, TDD)` to
  `(Step 3, TDD)`. Change only that name (allowed edit: stale names in
  docstrings).

## HOW
- New test file: copy the original import block, add
  `from tests.icoder._permissions_resolver_helpers import _rule`.
- Original: delete `_rule` and `_matcher`, add the same helper import.
- Remove unused imports in both files (ruff `F401` fix), then format.

## ALGORITHM
```
create helper module with _rule
create frame file: docstring, imports, _matcher, Step 4 section
delete _rule, _matcher, Step 4 section from original; import _rule
drop unused imports; format
verify counts, size, tests
```

## DATA
Test counts: original 29 + frame 17 = 46.

## Verification
- `--collect-only -q -n 0` on both files: 29 + 17.
- `check_file_size(max_lines=650)` does not list either file.
- Targeted tests of both files pass; project checks per CLAUDE.md.
