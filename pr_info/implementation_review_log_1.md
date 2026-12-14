# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

`src/mcp_coder/cli/commands/init.py:199` — low — `_read_text` decodes the target with strict UTF-8. If a repo has re-saved a deployed file in another encoding, `--update` (including `--dry-run`) stops with an uncaught `UnicodeDecodeError` traceback instead of reporting that file and carrying on.

**Decisions**:

tasks

- In src/mcp_coder/cli/commands/init.py around line 199, handle UnicodeDecodeError when `_read_text` reads an existing target file during `--update` (including `--dry-run`): report that file as not decodable/skipped and continue with the remaining files instead of raising a traceback. Add a unit test that writes a non-UTF-8 (e.g. cp1252 bytes) deployed file and asserts that `--update` and `--update --dry-run` both report the file and still process the others.

**Changes**:

applied
applied

## Round 2 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
