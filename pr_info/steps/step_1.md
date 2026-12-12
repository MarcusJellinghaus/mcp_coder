# Step 1: Config read — grant, test, Start, lanes, merge choice, capacity

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly. Test first: extend `test_epic_run_grants`, then edit the `epic_run` skill files. Change only what this step lists. Commit once, with the tests passing.

## WHERE

- `tests/icoder/test_repo_skills.py`
- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`

## WHAT

### Test (first)

In `tests/icoder/test_repo_skills.py`:

- Add the module constant `CONFIG_GET_GRANT = "Bash(mcp-coder config get *)"`.
- In `test_epic_run_grants(repo_skills: dict[str, ClaudeSkill]) -> None`, add `assert CONFIG_GET_GRANT in tools` and keep the existing assertions.
- Docstring: add one sentence saying the skill pre-approves only the read-only `mcp-coder config get`, run once per invocation (turn-scoped grant).

### `SKILL.md`

1. **Frontmatter:** add `- "Bash(mcp-coder config get *)"` to `allowed-tools`, after the two `tools/jenkins_watch*` entries.
2. **New "Flow" bullet `Start:`**, placed directly before the bullet "Build and show the status table":
   - Once per `/epic_run` invocation, after reading the journals and before the first status table, run exactly `mcp-coder config get --json` (no redirect, no `2>&1`). The grant lasts only for this turn; later turns use the values already read.
   - Read the stdout line starting with `{`. Use `epic_run.lanes`, `epic_run.merge` and `coordinator.executor_capacity` (`null` = unknown).
   - A `warning` on one of these three entries (`epic_run.*`, `coordinator.executor_capacity`) → one line to the user and a journal line. Warnings on any other key (e.g. `coordinator.cache_refresh_minutes`, `coordinator.dispatch_delay_seconds`) are neither shown nor journaled.
   - Journal one line with the values and their `source`. It is informational and not read back on resume.
   - Any non-zero exit → defaults: lanes 2, merge `ask`, capacity unknown. Tell the user in one line and journal `source: fallback (<first error line>)`. No text matching on the error.
   - One Bash-log line: `HH:MM | config | mcp-coder config get --json | no MCP tool; exit <code>`.
3. **"Flow" → `Lanes:`** "At most two lanes at a time." → "At most `lanes` lanes at a time (config, \"Start\")."
4. **"Flow" → status-table bullet:** "the latest merge opt-in line (on / off)" → "the latest `merge on|off` line".
5. **"Merging" → replace the `Opt-in:` bullet with `Merge choice:`** (the only place it is defined):
   - Merge is on or off. The latest journal `merge on|off` line wins. Without one, config `epic_run.merge` decides: `on` / `off` directly; `ask` → ask once, shown with the first status table: "merge this run's PRs myself? on / off".
   - The question doesn't block: merge counts as `off` until it is answered (so `status-10` rows get the ready-to-merge stop). The answer → journal line `merge on|off`.
   - Mid-run, the user can switch merge on (e.g. "merge on my own for this run") or off (e.g. "stop merging") → journal line `merge on|off`.
   - Switching merge on, including an `on` answer, counts as a new sighting for every sub-issue at `status-10` ("When").
6. **"Merging", wording:** in "Ready-to-merge stop", "opt-in off" → "merge off". In "When", "switching the opt-in on" → "switching merge on". In "Withdrawn while running", "switches the opt-in off" → "switches merge off".
7. **"Stops that need the user" → `Merge:`** add a first sub-bullet: "The start question when `epic_run.merge` is `ask` (\"Merging\", \"Merge choice\"); it doesn't block the run."
8. **"Writes without asking":** "while the opt-in is on (\"Merging\")" → "while merge is on (\"Merging\", \"Merge choice\")".
9. **"Logs" → Journal:** "merge opt-in `on` / `off` (`#N` = the run key)" → "`merge on` / `merge off`, also the answer to the start question (`#N` = the run key)". Add: "The config line from \"Start\" is not read back."

### `watch_list_mode.md`

In the "Epic mode" table, `waiting` row, Action column: E or X above 0 → one line (capacity, not a fault). With `coordinator.executor_capacity` set (C, `SKILL.md` "Start"), that line reads `waiting <entry> … (executor job X of C)`; when unset, the line stays as it is today. Leave the rest of the row unchanged.

## HOW

No code integration. `load_skills` parses the frontmatter; the test reads `allowed_tools` as today.

## ALGORITHM (skill start, as the text describes it)

```
read journals → held set, merge-self, hand-offs, latest `merge on|off`
run `mcp-coder config get --json`
exit != 0 → lanes=2, merge="ask", capacity=None; one line; journal fallback
else parse the "{" line; warnings → user + journal; journal values + source
merge = journal line if any, else config merge ("ask" → off until answered)
show status table (+ ask question if merge undecided)
```

## DATA

`config get --json` stdout line: `{"epic_run.lanes": {"value": 2, "source": "default"}, "epic_run.merge": {"value": "ask", "source": "config"}, "coordinator.executor_capacity": {"value": null, "source": "default"}, ...}`. An entry may carry `"warning": "…"`.
