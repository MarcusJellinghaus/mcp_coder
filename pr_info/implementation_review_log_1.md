# review-implementation review log 1

## Round 1 — 2026-12-21

**Findings**:

`src/mcp_coder/hub/core/watch/run_state.py:234` — high — When `run.toml` is missing, `RunConfigReader.read` resets `config` to `RunConfig()`, which drops `held`, `added`, `declined` and `merge`. The issue comment says a missing file must keep the last good values: on Windows, `save_file` unlinks the target before `os.replace`, so the file is briefly missing on every skill write. In that window the watcher sends decision events (`analyse`, `merge`, …) for held members, then sends `outside-blocker` again for declined ones once the file is back.
`src/mcp_coder/hub/core/watch/run_state.py:180` — high — The issue's `version = 1` rule is not implemented. An empty file, or one without `version`, parses as all defaults instead of keeping the last good values. `version` is not in `_ALLOWED` (line 24), so a file that follows the issue rule is rejected as `unknown key version` and the watcher never applies it.
`docs/hub/watch-contract.md:89` — medium — The contract says "A missing file means every default" and has no `version` field or rule. Per the issue comment it should say: `version = 1` is required; a missing or empty file, or one without `version`, keeps the last good values and prints a `note:`.
`.claude/skills/epic_run/SKILL.md:32` — medium — "Fresh → `run.toml` replaced by an empty one" breaks the issue rule that the file always contains `version = 1`. An empty file would also clear `held` for a running watcher. The `run.toml` section (line 69) doesn't say to write `version = 1` either.
`tests/hub/core/watch/test_run_state.py:166` — medium — The test asserts that a deleted `run.toml` resets to `RunConfig()`, which locks in the wrong behaviour. No test covers an empty file, a file without `version`, or the file vanishing mid-run while a member is held, which should give no decision event for that member.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/watch/run_state.py (RunConfigReader.read, ~line 234): when run.toml is missing, keep the last good RunConfig (held, added, declined, merge) instead of resetting to RunConfig(), and print a `note:` line, so a transient unlink during save_file on Windows does not trigger decision events for held members or re-send outside-blocker for declined ones.
- In src/mcp_coder/hub/core/watch/run_state.py: implement the `version = 1` rule — add `version` to `_ALLOWED` (line 24), require `version = 1`, and treat an empty file or a file without `version` like a missing file (keep last good values, print a `note:`). Reject an unsupported version value with a clear error that also keeps the last good values.
- In docs/hub/watch-contract.md (~line 89): replace "A missing file means every default" with the rule that `version = 1` is required, and that a missing or empty file, or one without `version`, keeps the last good values and prints a `note:`. Document the `version` field.
- In .claude/skills/epic_run/SKILL.md: change the Fresh step (line 32) to write a run.toml containing only `version = 1` instead of an empty file, and state in the run.toml section (~line 69) that every write must include `version = 1`.
- In tests/hub/core/watch/test_run_state.py: replace the test at ~line 166 that asserts a deleted run.toml resets to RunConfig() with one asserting the last good values are kept. Add tests for an empty file, a file without `version`, a file with `version = 1` being accepted, and run.toml vanishing mid-run while a member is held, which must produce no decision event for that member.

**Changes**:

applied
applied
applied
applied
applied
applied
