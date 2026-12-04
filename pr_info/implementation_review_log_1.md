# review-implementation review log 1

## Round 1 — 2026-12-04

**Findings**:

Review done: no critical or high findings. Pytest on the related suites passed (115 tests), and pylint, mypy, tach and lint-imports are clean. `check_file_size(750, show_allowlisted=True)` marks no allowlist entry as removable.

src/mcp_coder/cli/commands/check_file_sizes.py:96 — medium — `removeprefix("﻿")` contains a literal, invisible U+FEFF character. A reader can't see it, and an editor or formatter that strips BOM characters would silently turn this into `removeprefix("")` and break BOM handling. Use the escape `"\ufeff"` (or a named constant).
src/mcp_coder/cli/commands/check_file_sizes.py:117 — medium — same invisible literal U+FEFF in `current.removeprefix("﻿")`. Replace it with the same `"\ufeff"` escape or constant.
src/mcp_coder/cli/parsers.py:244 — low — the `--max-lines` help text is unchanged ("(default: 600)"). The issue asks for it to be updated now that the parser default is `None` and `--update-allowlist` requires an explicit value.
docs/cli-reference.md:548 — low — the exit-code bullet lists "2 unreadable allowlist" only. Exit 2 also covers update mode without `--max-lines`, an allowlist path outside the project, and write errors.
vulture_whitelist.py:45 — low — the new `_.count_lines` and `_.render_allowlisted` whitelist entries look unnecessary, because the CLI handler uses both names directly. This is from reading the code; vulture was not run.

**Decisions**:

tasks

- In src/mcp_coder/cli/commands/check_file_sizes.py:96, replace the invisible literal U+FEFF in `removeprefix("﻿")` with the escape `"\ufeff"`, or with a named module-level constant such as `_BOM = "\ufeff"`.
- In src/mcp_coder/cli/commands/check_file_sizes.py:117, replace the invisible literal U+FEFF in `current.removeprefix(...)` with the same `"\ufeff"` escape or constant used at line 96.
- In src/mcp_coder/cli/parsers.py:244, update the `--max-lines` help text. Drop the stale "(default: 600)" wording. Say that check mode falls back to 600 when the flag is omitted and that `--update-allowlist` requires an explicit value.
- In docs/cli-reference.md:548, expand the exit-code 2 bullet. It should cover every exit-2 case: unreadable allowlist, `--update-allowlist` without `--max-lines`, an allowlist path outside the project, and errors writing the allowlist.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-04

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
