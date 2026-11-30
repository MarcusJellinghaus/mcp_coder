# Step 2 — Move the watcher's CLI and client-setup helpers (move only)

See [summary.md](./summary.md) for the overall design. Step 1 created
`tools/jenkins_watch_since.py`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). Implement only
> this step: a pure move, no logic changes, no test changes. Run pylint, pytest (fast unit
> tests) and mypy as described in `.claude/CLAUDE.md`; all must pass. Check the file sizes,
> format, then make one commit.

## Why

`tools/jenkins_watch.py` is about 599 lines after #1513 and #1519. Step 3 adds about 35
lines and step 4 a docstring paragraph. This step frees about 60 lines first, so the
feature step stays a feature-only diff.

## WHERE

- `tools/jenkins_watch.py`
- `tools/jenkins_watch_since.py`

## WHAT

Move these top-level functions from `tools/jenkins_watch.py` (the block between `watch()`
and `main()`) to `tools/jenkins_watch_since.py`, unchanged:
- `build_name`
- `configured_executor_job`
- `make_client`
- `positive_float`

**#1519 already moved `positive_float()`** (its fallback puts it in
`tools/jenkins_watch_output.py`): leave it there. Do not move it again, and do not add a
copy to `jenkins_watch_since.py`. Move only the other three, and keep the watcher's
existing import of `positive_float` from `jenkins_watch_output`. Step 3's `since_arg`
then imports `positive_float` from `jenkins_watch_output` (a stdlib-only sibling, so no
import cycle).

## HOW

- Try `move_symbol` first. The sibling-import setup (`sys.path[0]`) may stop rope from
  rewriting the imports; then move the whole function definitions by hand, with nothing
  changed inside them.
- `tools/jenkins_watch_since.py` gets the imports the moved code needs (`argparse`, `re`,
  `sys`, `JenkinsClient`, `JenkinsError`, `get_jenkins_config`, `load_config`). It still
  imports only `jenkins_watch_labels` among the sibling scripts (plus `jenkins_watch_output`
  in the #1519 case above), never `jenkins_watch`.
- The watcher imports the moved names in one sibling import, with the same comment and
  ignores as its `jenkins_watch_labels` import:
  ```python
  # Sibling script in tools/; resolved at runtime via sys.path[0].
  from jenkins_watch_since import (  # type: ignore[import-not-found]  # pylint: disable=import-error
      build_name, configured_executor_job, make_client, positive_float,
  )
  ```
  Drop the imports `tools/jenkins_watch.py` no longer uses (e.g. `get_jenkins_config`,
  `load_config`).
- `main()` looks the names up as module globals of `jenkins_watch`, so the existing tests'
  `monkeypatch.setattr(jenkins_watch, "make_client", ...)` and
  `monkeypatch.setattr(jenkins_watch, "configured_executor_job", ...)` still take effect.
- Add one sentence to the `jenkins_watch_since` module docstring: it also holds the
  watcher's command-line and client-setup helpers.

## Verify

- No test file changes; the pytest test count is unchanged.
- Compact diff: only the moved functions, imports and the docstring sentence.
- `check_file_size`: `tools/jenkins_watch.py` at most 600 lines.
