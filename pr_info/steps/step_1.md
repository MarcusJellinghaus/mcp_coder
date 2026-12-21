# Step 1 — Delete the old watcher code, its tests and the orphaned helpers

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This step only deletes code: add no code and no tests. Leave the skills and the
> docs for steps 2 and 3. Run the project's checks, then make one commit.

## TDD note

Nothing new is tested. The "test" half of this step is deleting the tests of the
deleted code. The rest of the suite must stay green; it shows that nothing still
uses the deleted code.

## Precondition

Before deleting, search `src/` and `tests/` for imports of `mcp_coder.jenkins_tools.watch`
and the `watch_*` modules listed below. Allowed hits: the files deleted in this step,
`tests/jenkins_tools/conftest.py` and `tests/tools/test_jenkins_launchers.py`. Any
other importer → write one line to `pr_info/.blocked.txt` and stop.

## WHERE / WHAT

### Delete files

- `tools/jenkins_watch.py`, `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat`
- `tools/jenkins_watch_follow.py`, `tools/jenkins_watch_follow.sh`, `tools/jenkins_watch_follow.bat`
- `src/mcp_coder/jenkins_tools/`: `watch.py`, `watch_cli.py`, `watch_epic.py`,
  `watch_issues.py`, `watch_labels.py`, `watch_output.py`, `watch_prs.py`,
  `watch_since.py`, `watch_stuck.py`. Their three `# noqa: C901  # complexity baseline, #1879`
  sites go with them.
- `tests/jenkins_tools/test_watch*.py` (all 17 files: `test_watch.py`, `test_watch_cli.py`,
  `test_watch_cli_issues.py`, `test_watch_epic.py`, `test_watch_epic_mode.py`,
  `test_watch_epic_mode_candidates.py`, `test_watch_epic_polls.py`, `test_watch_github.py`,
  `test_watch_issues.py`, `test_watch_labels.py`, `test_watch_labels_github.py`,
  `test_watch_list.py`, `test_watch_log_cache.py`, `test_watch_output.py`,
  `test_watch_prs.py`, `test_watch_since.py`, `test_watch_stuck.py`).
  Delete every file matching the glob, even if the count differs.
- `tests/tools/test_jenkins_watch_follow.py`

### Edit tests

- `tests/jenkins_tools/conftest.py`: remove `from mcp_coder.jenkins_tools import watch_cli`
  and the autouse fixture `_no_log_cache`. Keep the rest of the file (`fixture_client`,
  the integration fixture re-exports).
- `tests/tools/test_jenkins_launchers.py`: remove `test_watch_launcher_calls_run`.
- `tests/jenkins_operations/test_executor.py`: remove `test_group_name_pattern_is_unchanged`
  and the parametrized `test_issue_pattern_text_is_unchanged` (with its decorator).
- `tests/jenkins_operations/test_console_log.py`: remove `test_read_log_label_matches_log_label`
  (`read_log` is tested on its own).
- `tests/config/test_label_config_bundled.py::test_only_pr_created_has_bots_follow_up`:
  docstring → `"""mcp-coder watch keeps watching on these labels; only status-10 qualifies."""`

### Edit source

- `src/mcp_coder/jenkins_operations/executor.py`: delete `GROUP_NAME` and
  `def issue_pattern(issue: int, repo: str | None) -> re.Pattern[str]`. Keep `_SEP`,
  `BUILD_NAME`, `BUILD_LABEL`, `parse_build_name`, `parse_build` and `find_waiting_build`.
  `re` stays imported, because `BUILD_NAME` and `BUILD_LABEL` use it.
- `src/mcp_coder/jenkins_operations/console_log.py`:
  - delete `def log_label(text: str) -> str | None`. Keep `read_log`, `watch_log_filename`,
    `current_status` (its `log_label` *parameter* is unrelated and stays);
  - module docstring line 1: "The label-from-log parser and the status merge of Jenkins watch."
    → "The label-from-log parser and the status merge used by the hub and `mcp-coder watch`.";
  - the `LABEL_CHANGE` comment: "jenkins_watch parses saved logs with it:" →
    "the hub and mcp-coder watch parse console logs with it:".
- `src/mcp_coder/jenkins_tools/__init__.py`: the Responsibility line
  "build listing, log download,\n    log classifier, watcher." → "build listing, log download\n    and log classifier."
- `src/mcp_coder/utils/watch_follow.py` docstring: drop the sentence
  "``tools/jenkins_watch_follow.py`` stays as the fallback follower."

### Edit config

- `tach.toml`, module `mcp_coder.jenkins_tools`:
  ```toml
  # Jenkins command-line front-ends (build listing, log download, classifier)
  # launched by tools/jenkins_*.py. Jenkins API logic stays in jenkins_operations.
  depends_on = [
      { path = "mcp_coder.jenkins_operations" },
      { path = "mcp_coder.utils" },
  ]
  ```
- `vulture_whitelist.py`:
  - remove `_._no_log_cache` and its comment;
  - remove `_.fixture_epic_fakes`, `_.fixture_fake_cache`, `_.fixture_fake_setup`
    and their comments;
  - keep `_.fixture_fakes`; its comment becomes
    `# tests/hub/core/cycles/test_interactive_reconcile.py and tests/services/issue_timeline/conftest.py -`
    `# fixture registered via @pytest.fixture(name="fakes") and injected by pytest.`

## ALGORITHM

```
check precondition (importers) → else blocked
delete files listed above
edit tests, source, config as listed
search src/ tests/ tools/ tach.toml vulture_whitelist.py for
    watch_(cli|labels|issues|epic|prs|since|stuck|output)\b|jenkins_watch(_follow)?\.(py|sh|bat)|\bGROUP_NAME\b|\bissue_pattern\(|\blog_label\(
    → no hits (`GROUP_NAMES` and `jenkins_issue_patterns.toml` don't match; the kept
      `log_label` parameter / attributes are never called, so `\blog_label\(` skips them)
run the project's checks; the issue requires tach, lint-imports, vulture, mypy, ruff and the unit tests to pass
```

If vulture or tach reports an item the issue doesn't list (e.g. another helper left
without a user), don't delete it: write one line to `pr_info/.blocked.txt` and stop.

## DATA

No new data structures. Removed public names: `executor.GROUP_NAME`,
`executor.issue_pattern`, `console_log.log_label`, and every name of the deleted
`jenkins_tools.watch*` modules.

## Commit

`refactor(jenkins_tools): remove the old Jenkins watcher code`
