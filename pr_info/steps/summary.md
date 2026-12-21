# Summary — #1878 refactor(jenkins_tools): remove the old Jenkins watcher

## Goal

Pure deletion. `mcp-coder watch` (#1876, #1905) replaced the old Jenkins watcher; the
old watcher, its launchers, its tests and the helpers only it used are dead code. No
new code is added. The `/jenkins_watch` skill's two remaining uses of the old tool
(`--list`, `--inspect`) move to tools that already exist (`tools/jenkins_builds.sh`,
`tools/jenkins_download_log.sh`).

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Architectural / design changes

- **`jenkins_tools` shrinks to the build tools.** It keeps `builds`, `download_log`,
  `download_logs`, `classify_logs` and their `tools/jenkins_*` launchers. It stays a
  package; `.importlinter` entries are package-level and stay unchanged.
- **Narrower dependencies.** In `tach.toml`, `mcp_coder.jenkins_tools` now depends
  only on `mcp_coder.jenkins_operations` and `mcp_coder.utils` (the remaining modules
  import nothing else). `workflow_utils`, `config`, `mcp_workspace_git` and
  `mcp_workspace_github` are dropped.
- **`jenkins_operations` loses three orphaned helpers:** `executor.GROUP_NAME`,
  `executor.issue_pattern`, `console_log.log_label`. Everything else there stays.
  It is used by the hub (`watch_log_filename`, `changed_builds`, `build_end`,
  `current_status`, `IssueRead`, `status_labels`, `parse_build_name`) or by the
  coordinator (`find_waiting_build`).
- **One watcher, one follower.** `mcp-coder watch` and `mcp-coder watch --follow`
  (`utils/watch_follow.py`) are the only watcher and follower. The fallback path in
  the skills is gone.
- **Skill tooling:** for build lists and logs, `/jenkins_watch` now uses
  `tools/jenkins_builds.sh --name-pattern` and `tools/jenkins_download_log.sh`. Both
  are marked "mcp-coder repository only", because `init` deploys the skill to other
  repos where `tools/` doesn't exist.
- **Not carried over** (#1874 decision 3): the `--job` path, and label-only watching
  of repos without a `[coordinator.repos.*]` section.

## Kept on purpose

- `jenkins_operations.console_log.watch_log_filename`: `hub/core/watch/builds.py` uses it.
- `utils/argparse_types` (`positive_float`, `since_arg`) and `utils/tee_output`:
  `cli/commands/watch.py` uses them.
- `jenkins_operations.executor.find_waiting_build`: the coordinator uses it.
- The vulture whitelist entry `_.fixture_fakes`: hub and issue-timeline tests use
  that fixture name.
- Snapshot docs keep their mentions: `docs/hub/data-inventory/*` and
  `docs/hub/watch-contract.md`, except contract lines 3 (dead link) and 39.

## Files

### Deleted

```
tools/jenkins_watch.py, tools/jenkins_watch.sh, tools/jenkins_watch.bat
tools/jenkins_watch_follow.py, tools/jenkins_watch_follow.sh, tools/jenkins_watch_follow.bat
src/mcp_coder/jenkins_tools/watch.py
src/mcp_coder/jenkins_tools/watch_cli.py
src/mcp_coder/jenkins_tools/watch_epic.py
src/mcp_coder/jenkins_tools/watch_issues.py
src/mcp_coder/jenkins_tools/watch_labels.py
src/mcp_coder/jenkins_tools/watch_output.py
src/mcp_coder/jenkins_tools/watch_prs.py
src/mcp_coder/jenkins_tools/watch_since.py
src/mcp_coder/jenkins_tools/watch_stuck.py
tests/jenkins_tools/test_watch*.py          (17 files)
tests/tools/test_jenkins_watch_follow.py
docs/hub/watch-test-mapping.md
```

### Modified

```
tach.toml
vulture_whitelist.py
src/mcp_coder/jenkins_tools/__init__.py
src/mcp_coder/jenkins_operations/executor.py
src/mcp_coder/jenkins_operations/console_log.py
src/mcp_coder/utils/watch_follow.py
tests/jenkins_tools/conftest.py
tests/tools/test_jenkins_launchers.py
tests/jenkins_operations/test_executor.py
tests/jenkins_operations/test_console_log.py
tests/config/test_label_config_bundled.py
.claude/skills/jenkins_watch/SKILL.md
.claude/skills/epic_run/SKILL.md
docs/hub/architecture.md
docs/hub/open-decisions.md
docs/hub/data-model.md
docs/hub/watch-contract.md
docs/hub/data-inventory/README.md
docs/repository-setup/internal.md
docs/repository-setup/claude-permissions/design-concept.md
docs/repository-setup/claude-permissions/tool-inventory.md
```

### Created

None.

## Steps

1. [step_1.md](step_1.md): delete the old watcher code, its tests and the orphaned
   helpers; update config and docstrings. One atomic commit, because any part left
   out breaks tests, vulture or tach.
2. [step_2.md](step_2.md): skills (`jenkins_watch`, `epic_run`).
3. [step_3.md](step_3.md): live docs, the leftover search and the final checks.

## After merge (user, not this PR)

Remove `Bash(tools/jenkins_watch.sh:*)` and `Bash(tools/jenkins_watch_follow.sh:*)`
from `.claude/settings.local.json`. It is a protected file.
