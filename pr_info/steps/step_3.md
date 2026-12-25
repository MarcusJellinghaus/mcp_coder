# Step 3 — Skills: `/epic_run` follows with `--important-only`; `/jenkins_watch` "too old" rule

## LLM prompt

> Read `pr_info/steps/summary.md` (section 2) and this file. Implement Step 3 only: edit the two skill files as described. Steps 1 and 2 are done: `mcp-coder watch --follow FILE --important-only` exists. Docs only, no code; one commit.

## Precondition

`src/mcp_coder/cli/commands/watch.py` defines `--important-only`. If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`
- `.claude/skills/jenkins_watch/SKILL.md`

## WHAT / HOW

`.claude/skills/epic_run/SKILL.md`, step 6 "Watcher" in "Start":
- Today the Monitor is armed "on `mcp-coder watch --follow` as there". Change that to the command `mcp-coder watch --follow <run folder>/watch_<n>.out --important-only`, otherwise as `/jenkins_watch` step 1.4 (`timeout_ms`, re-arm with the same command).
- Add one clause: the flag hides `still watching`, label, `waiting:` and build-start lines; the full output stays in `watch_<n>.out`.
- Step 7, "Old installed tool", needs no change: the `watching` line still passes.

`.claude/skills/epic_run/watch_list_mode.md`, "Watch list" (list mode, `--issues`):
- Where the watcher is started or restarted through `/jenkins_watch` step 1, arm its Monitor with `mcp-coder watch --follow <run folder>/watch_<n>.out --important-only`, the same command as epic mode; re-arm with the same command.
- List mode still gets everything it acts on: `RESULT:` lines and the `<entry> PR created` line pass the filter.
- Line 3 says `/jenkins_watch`'s watcher mechanics (run folder, n, Monitor, reading the output) "apply unchanged": qualify it, since both modes arm the Monitor with `--important-only`.

`.claude/skills/jenkins_watch/SKILL.md`, "Notices while the watch runs", row "Follower non-zero exit":
- Extend the "too old" match to: exit 2 with `unrecognized arguments: --follow` **or** `unrecognized arguments: --important-only` (or `invalid choice: 'watch'`) → the installed mcp-coder is too old, as today; don't re-arm.
- `/jenkins_watch`'s own Monitor command stays without the flag; without it, everything works as today.

Keep the edits minimal; follow CLAUDE.md "Writing style".

## ALGORITHM

None (text edits).

## DATA

None.

## TESTS

None: the skill files have no tests. Slow / integration tests: none.
