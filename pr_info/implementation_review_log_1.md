# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

.claude/skills/epic_run/SKILL.md:168 — low — The general rule "An event while a question is open: handle it, then show the question again" also covers the non-blocking merge `ask` question. If the user never answers, the question is shown again after every event, which contradicts "ask once, shown with the first status table" at line 103. Exempt the start merge question from the re-show rule.
docs/repository-setup/claude-permissions/tool-inventory.md:142 — low — The new row says `config get` reads "allowlisted config values (`epic_run.*`, `coordinator.executor_capacity`)". The CLI allowlist also includes `coordinator.cache_refresh_minutes` and `coordinator.dispatch_delay_seconds`, and the skill's all-keys `--json` call returns them too. Either say these are the keys the skill uses, or list the full allowlist.
tests/icoder/test_repo_skills.py:60 — low — The docstring says the skill pre-approves "only" `mcp-coder config get` among `mcp-coder` commands, but only the presence of that grant and the absence of `merge-pr` are asserted. Assert that `config get` is the only `mcp-coder` entry in the skill's `allowed-tools` (for example by filtering the entries containing `mcp-coder`), so the docstring's claim is checked.

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md around line 168, add an exception to the rule "An event while a question is open: handle it, then show the question again" for the non-blocking start merge `ask` question, so it is asked once with the first status table (as line 103 says) and is not shown again after each event.
- In docs/repository-setup/claude-permissions/tool-inventory.md line 142, fix the `config get` row. Either describe `epic_run.*` and `coordinator.executor_capacity` as the keys the skill uses, or list the full CLI allowlist, which also includes `coordinator.cache_refresh_minutes` and `coordinator.dispatch_delay_seconds`.
- In tests/icoder/test_repo_skills.py around line 60, filter the epic_run skill's `allowed-tools` entries that contain `mcp-coder` and assert that the `mcp-coder config get` grant is the only one. This checks the docstring's "only" claim, beyond the current presence and `merge-pr` absence checks.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

Review done: one low-severity finding, no other substantive issues.

tests/icoder/test_repo_skills.py:50 — low — The `test_epic_run_is_user_only` docstring still says the skill merges "after the run's opt-in". This diff removes the opt-in from SKILL.md (it is now "merge is on for the run", set by config `epic_run.merge` or the journal), so reword the docstring in this file, which the diff already edits. The plan review raised this as a Boy Scout fix, but it never became a task.

**Decisions**:

tasks

- In tests/icoder/test_repo_skills.py around line 50, reword the `test_epic_run_is_user_only` docstring. Replace "after the run's opt-in" with wording that says merging happens when merge is on for the run, set by the config value `epic_run.merge` or by the journal.

**Changes**:

applied
applied

## Round 3 — 2026-12-13

**Findings**:

Review done; I found no critical or high issues, only one low one.

.claude/skills/epic_run/SKILL.md:141 — low — Before comparing titles, the "Unexpected state" check only says to strip the `[untrusted @login] ` prefix. Rows from the per-event `order="work"` call (line 23) also put `[blocks N] [path P] [critical] [cycle]` before the title, and `[path P]` is not among the markers line 26 names. So these markers could be read as part of the title and trigger a false "Unexpected state" stop. The `[blocked by …]` prefix that already existed had the same gap, so most of this was there before this change.

**Decisions**:

dismiss

**Changes**:

dismiss
