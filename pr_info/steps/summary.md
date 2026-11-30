# #1519 — jenkins_watch: report each step in the chat (Monitor tool)

## Goal

`/jenkins_watch` runs the watcher as a background Bash command, so the chat sees nothing until it
exits. After this change, each new build, status change and `RESULT:` line is reported in the chat
while the watch runs:

```
watcher (background Bash, unchanged)  --output-->  <run folder>/watch_<n>.out
                                                          |
Monitor  ->  tools/jenkins_watch_follow.sh <file>  -------+  (prints event lines only)
                                                          |
                                                    <file>.cursor  (byte offset, survives re-arms)
```

The watcher's completion notice is still the trigger to act. The Monitor only reports.

## Precondition

The work builds on #1513 (it splits `tools/jenkins_watch.py`, adds `tools/jenkins_watch_labels.py`,
the start note in `main()`, and new `SKILL.md` rows). Step 1 doesn't depend on it. Steps 2 and 3
check for it first.

## Architectural / design changes

1. **New follower script `tools/jenkins_watch_follow.py`** (stdlib only, so downstream repos can
   use it without an mcp-coder install).
   - Input: the watcher's output file path.
   - State: a byte-offset cursor in `<file>.cursor`, saved after every line (temp file +
     `os.replace`). A re-armed Monitor resumes exactly where the last one stopped: a kill repeats
     at most one line and never skips one.
   - Output: only event lines (`[HH:MM:SS] ` timestamped `say()` lines and `  label: ` lines);
     log-scan lines stay in the file.
   - Exit: 0 right after printing the `RESULT:` line. 1 if the file disappears after something
     was read (run folder deleted), or if stdout fails. Argparse errors exit 2.
   - Opens the file once per poll (about 1 s) and never holds it open, so Windows can delete the
     run folder.
2. **New watcher option `--output FILE`** (watch mode only) in `tools/jenkins_watch.py`.
   - A minimal tee object (`write` + `flush`) replaces `sys.stdout` in `main()`, so every
     stdout line is also written to the file, including `inspect_log()`'s plain `print()` lines.
     A `try/finally` restores `sys.stdout` and closes the file.
   - The file is created exclusively (`open(..., "x")`) and its folder is created if missing. An
     existing file is an argparse error (exit 2), so two watcher runs never share a file and a
     restart never replays an old `RESULT:`.
   - To keep `main()` within pylint's limits, the code from `make_client()` to the end of
     `main()` moves unchanged into a helper `run(...)`. `main()` keeps parsing, validation and the
     output wrapping.
   - #1513's start note goes through `say()`, so it carries the timestamp and reaches the chat.
3. **Skill flow** (`.claude/skills/jenkins_watch/SKILL.md`). Each start or restart:
   - picks a new `watch_<n>.out`;
   - starts the watcher with `--output`;
   - arms one Monitor on the follower and re-arms it on expiry.

   Then `TaskStop` on the completion notice, before any restart and before cleanup. The rules for
   Monitor end notices sit in one table.
4. **No new permissions in `settings*.json`:** #1521 already added the follower's allow rule. The
   skill's `allowed-tools` adds `Bash(tools/jenkins_watch_follow.sh *)` and `TaskStop`.

Rejected as more complex or as breaking requirements: reading Claude Code's task output file, a
shell redirect, the Monitor running the watcher itself, a quiet-timer or deadline in the
follower.

## Files

| File | Change | Step |
|---|---|---|
| `tools/jenkins_watch_follow.py` | new: the follower | 1 |
| `tools/jenkins_watch_follow.sh`, `tools/jenkins_watch_follow.bat` | placeholder → real wrapper | 1 |
| `tests/tools/test_jenkins_watch_follow.py` | new: follower tests | 1 |
| `tools/jenkins_watch.py` | `--output`, `Tee`, `run()` helper, start note via `say()`, docstring `Usage:` | 2 |
| `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat` | usage comment: `--output FILE` | 2 |
| `tests/tools/test_jenkins_watch.py` | `--output` tests | 2 |
| `.claude/skills/jenkins_watch/SKILL.md` | flow, `allowed-tools`, intro | 3 |
| `.claude/CLAUDE.md` | Jenkins bullet | 3 |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | follower row | 3 |
| `docs/repository-setup/internal.md` | tools table | 3 |
| `docs/processes-prompts/claude_cheat_sheet.md` | `/jenkins_watch` line | 3 |

No new folders or packages. No change to `src/`.
