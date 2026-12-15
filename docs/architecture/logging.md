# Logging: which level for what

The CLI default is `--log-level OUTPUT`. The coordinator defaults to INFO and passes its level to the executor commands (`workflows/coordinator/command_templates.py`); Jenkins executor runs use the configured level — this repo's Jenkins setup runs them at OUTPUT.

The OUTPUT log alone should tell what the run did, why it took each branch, and how it ended. Jenkins marks a build UNSTABLE on any `WARNING:` / `ERROR:` line, so a run that went as expected prints neither.

| Level | Use for | Example |
|---|---|---|
| ERROR | The run failed — one failure report, where the failure is decided | the failure banner (`handle_workflow_failure`), e.g. its `Error: <reason>` line |
| WARNING | The run goes on, but with a weaker result than intended, or a configuration problem; a human should look | `WARNING: pytest marker "integration": no tests selected - its 1 test also carries "claude_cli_integration" (excluded). Remove the marker or the second tag` |
| OUTPUT | The story: stage starts, decisions with their reason, a stage failure the run recovers from, unusual outcomes that ended fine, the end line, label changes | `Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py) - aborted, branch unchanged` |
| INFO | Detail inside a stage: guards, sub-steps, retries, check results, file paths, `log_phase` timings | `test@unattended ok: 5210 passed (9m 40s)` |
| DEBUG | Mechanics: commands and their output, prompts, permissions | `git rebase origin/main` |

## Rules

1. **The code that knows the consequence picks the level.** Libraries and step functions return expected outcomes (conflict, nothing to do, already up to date) and log them at INFO at most; the workflow decides OUTPUT, WARNING or ERROR.
2. **An expected path is never a WARNING.** A fallback about to run is OUTPUT.
3. **A configuration problem is a WARNING, even when the run can continue** — one line that names the cause and the fix (e.g. a pytest marker group that can never select a test, MarcusJellinghaus/mcp-tools-py#328).
4. **One failure report per failed run.** The shared failure banner (`handle_workflow_failure`: `WORKFLOW FAILED` / `Category:` / `Stage:` / `Error:`) counts as one. Code that raises or returns an error to its caller doesn't also log it as ERROR.
5. **OUTPUT line shapes:** stage start `<Stage>[ n/m]: <what>`; stage result only when it says something new; end line `<Workflow>: <ok|failed> - <key facts> (<duration>)`; label line from `update_workflow_label`.
6. **Plain words, not internal values:** `stopped on conflicts (likely in 2 file(s): …)`, not `conflict`.
7. **Durations on OUTPUT** only on the end line and on result lines that are on OUTPUT anyway (e.g. `Conflicts resolved (39s)`); long check stages report their time through the end line (`checks 28m 0s`).

## Detailed log file (Jenkins)

Inside a Jenkins executor build, every `mcp-coder` command also writes its log at INFO to a file, so the INFO detail and the `log_phase` lines survive an OUTPUT console. Jenkins archives `repo/logs/**`.

- **Gate:** `BUILD_URL` is set and `MCP_CODER_PROJECT_DIR` names an existing directory (`cli/pipeline.py`, `_detailed_log_file`). Local runs have no `BUILD_URL`; the coordinator job has no `MCP_CODER_PROJECT_DIR`. Neither writes a file.
- **Location:** `$MCP_CODER_PROJECT_DIR/logs/mcp_coder_<command>_<UTC %Y%m%dT%H%M%SZ>_<pid>.jsonl`; `<command>` is the hyphenated command name, e.g. `mcp_coder_gh-tool-set-status_20261214T101500Z_4242.jsonl`.
- **Format:** JSON lines at INFO, one record per line, with keys `asctime, levelname, name, message, module, funcName, lineno, timestamp`. `timestamp` is aware UTC ISO 8601.
- **Console:** keeps `--log-level`; only the file is at INFO.
- **Fallback:** if the file cannot be opened, logging falls back to the console only and logs one notice at OUTPUT (`Detailed log file not written (<path>): <error>`), not WARNING (rule 2). The command continues.
- **Target repos** must gitignore `logs/`; `mcp-coder init` writes `/logs/` to `.gitignore`.

## Example: fix-conflict

Success via LLM rebase:

```
Rebase 1/2: git-only rebase onto origin/main
Git-only rebase stopped on conflicts (likely in 2 file(s): src/a/theme.py, src/b/main_window.py) - aborted, branch unchanged
Rebase 2/2: LLM rebase onto origin/main
Resolving 2 conflicted file(s) via LLM: src/a/theme.py, src/b/main_window.py
Conflicts resolved (39s)
Force-pushed 1732-feat-hub-dark-mode (with lease)
Fix conflict: ok - LLM rebase, 2 file(s) resolved, no regressions (36m 0s, checks 28m 0s)
Successfully updated issue #1732 label: status-72:fixing-merge-conflict → status-10:pr-created
```

LLM rebase fails:

```
Rebase 1/2: git-only rebase onto origin/main
Git-only rebase stopped on conflicts (likely in 2 file(s): theme.py, main_window.py) - aborted, branch unchanged
Rebase 2/2: LLM rebase onto origin/main
Resolving 2 conflicted file(s) via LLM: theme.py, main_window.py
Conflicts resolved (41s)
LLM rebase failed: 3 unfixed regression(s); pre-rebase state restored
ERROR: ============================================================
ERROR: WORKFLOW FAILED
ERROR: Category: pr_merge_conflict
ERROR: Stage: Merge-conflict verdict
ERROR: Error: still conflicting - rebase stopped on conflicts - 3 unfixed regression(s); pre-rebase state restored
ERROR: ============================================================
Successfully updated issue #1732 label: status-72:fixing-merge-conflict → status-74:pr-merge-conflict
```

Git-only success:

```
Rebase 1/2: git-only rebase onto origin/main
Fix conflict: ok - git-only rebase (1m 12s)
```

`mcp-coder rebase` (interactive) shares the rebase lines but keeps its start and check-stage lines at OUTPUT; instead of `LLM rebase failed: <reason>` it logs `Aborted: <reason>` at OUTPUT for exit 1 and a rejected push, and the bare reason at ERROR for exit 2 (guards, base, branch check).
