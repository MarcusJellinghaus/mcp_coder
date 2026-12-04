# Step 9 — Watch loop and `watch_cli` (`main`, `run`); watcher launcher

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_9.md`)
only. TDD: move/write the tests first, then the code. Run the summary's checks, then commit.

## Precondition

`tools/jenkins_watch.py` contains `def watch(` and `def main(`. If not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- Move `tools/jenkins_watch.py` → `src/mcp_coder/jenkins_tools/watch.py`
  (`mcp__mcp-workspace__move_file`), then split: `main` goes to the new
  `src/mcp_coder/jenkins_tools/watch_cli.py`.
- New launcher: `tools/jenkins_watch.py`
- Modified: `docs/repository-setup/internal.md` (watcher row: code in
  `mcp_coder.jenkins_tools.watch` / `watch_cli`), `vulture_whitelist.py` (path comments of
  the moved watcher tests)
- Tests: move `tests/tools/test_jenkins_watch.py` → `tests/jenkins_tools/test_watch.py`
  (watch-loop tests) and split its `main` tests into `tests/jenkins_tools/test_watch_cli.py`;
  move `test_jenkins_watch_github.py`, `_issues`, `_labels`, `_labels_github`, `_list`,
  `_prs`, `_since` → `tests/jenkins_tools/test_watch_<x>.py`; extend
  `tests/tools/test_jenkins_launchers.py`

## WHAT

```python
# watch.py — module docstring (the watcher's full behaviour/RESULT description),
# constants, say(message: str) -> None, watch(...) -> str  (unchanged)

# watch_cli.py
def main(argv: list[str] | None = None) -> int: ...   # moved unchanged
def run() -> None: ...
```

Launcher:

```python
#!/usr/bin/env python3
"""Watch Jenkins builds and exit when something needs a look. Code: mcp_coder.jenkins_tools.watch.

Usage:
    (the four usage lines of today's docstring)
"""

from mcp_coder.jenkins_tools.watch_cli import run

if __name__ == "__main__":
    run()
```

## HOW

- `watch_cli.py` imports: `make_client` from `.builds`; `configured_executor_job`,
  `build_name`, `since_arg` from `.watch_since`; `say`, `watch`, `LOG_CHECK_MINUTES` from
  `.watch`; `github_setup`, `inspect_log` from `.watch_labels`; `setup_issues`,
  `combined_pattern`, `issue_pattern`, `WatchList` from `.watch_issues`;
  `Options`, `list_line`, `positive_float`, `tee_output` from `.watch_output`.
  Names are imported so tests patch `watch_cli.make_client`, `watch_cli.watch`,
  `watch_cli.github_setup`, `watch_cli.setup_issues`, `watch_cli.configured_executor_job`.
- `watch.py` drops the imports only `main` used. It must end well under 750 lines.
- `run()` holds the old `__main__` block, in this order, outside `main()`, with its comments:
  `sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]`,
  `logging.disable(logging.ERROR)`, `sys.exit(main())`. Docstring explains why
  (`→` on a cp1252 console; library logs after the `RESULT:` line; process-global).
- Exit codes, stdout, `RESULT:` lines and `--output` behaviour are unchanged.

## ALGORITHM

```
def run() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logging.disable(logging.ERROR)
    sys.exit(main())
```

## DATA

`main` returns 0 / 3 as today; `parser.error` exits 2.

## Tests (first)

- `test_watch.py`: `from mcp_coder.jenkins_tools import watch as jenkins_watch` (keep the
  alias to limit churn); no `sys.path` insertion; helpers (`build`, `FakeClock`,
  `client_listing`, ...) stay here and the other moved tests import them from
  `tests.jenkins_tools.test_watch` / `tests.jenkins_tools.test_watch_list`.
- `test_watch_cli.py`: every test that calls `main` — the 17 `make_client` patches from
  `tests/tools/test_jenkins_watch.py` (the other 2 are in `test_jenkins_watch_list.py` and
  stay in `test_watch_list.py`, see below) and the `watch` / `github_setup` /
  `configured_executor_job` patches target `watch_cli`;
  `jenkins_watch.main(...)` → `watch_cli.main(...)`; `jenkins_watch.say` stays on `watch`.
  The blank-credential test from step 2 moves here.
- `test_watch_list.py`: its 2 `make_client` patches and the `setup_issues` /
  `github_setup` / `watch` patches target `watch_cli`.
- New `run()` test: replace `sys.stdout` with a fake whose `reconfigure` appends
  `"reconfigure"` to a list; patch `watch_cli.logging.disable` to append `"disable"` (so
  the real process-global disable never happens) and `watch_cli.main` to append `"main"`
  and return 5; assert `SystemExit(5)` and order `["reconfigure", "disable", "main"]`.
- Launcher smoke test: patch `watch_cli.run` with a function raising `SystemExit(4)`;
  `runpy.run_path(".../tools/jenkins_watch.py", run_name="__main__")` raises code 4.
- After the move `tests/tools` holds only `conftest.py` (sys.path for the follower),
  `test_jenkins_watch_follow.py`, `test_jenkins_launchers.py` and the non-Jenkins tests.
- `vulture_whitelist.py`: path comments `tests/tools/test_jenkins_watch_issues.py` →
  `tests/jenkins_tools/test_watch_issues.py`, `tests/tools/test_jenkins_watch_labels_github.py`
  → `tests/jenkins_tools/test_watch_labels_github.py`,
  `tests/tools/test_jenkins_classify_logs.py` → `tests/jenkins_tools/test_classify_logs.py`
  (if not done in step 7).
- `vulture_whitelist.py`: delete the step-8 block marked
  `# TEMPORARY (removed in step 9): watcher helpers whose only caller is tools/jenkins_watch.py`
  (`configured_executor_job` and the other entries in it). `watch_cli.py` / `watch.py` in
  `src` now call them, and vulture must pass without those entries.

## Final check (part of this step)

- `search_files` for `jenkins_watch_labels|jenkins_watch_issues|jenkins_watch_prs|jenkins_watch_since|jenkins_watch_output`
  outside `pr_info/`: only historical text may remain (none in code or docs).
- `tools/jenkins_*.py` other than `jenkins_watch_follow.py` contain only the launcher.

## Commit

`refactor(jenkins_tools): move the watch loop into src; tools launcher only`
