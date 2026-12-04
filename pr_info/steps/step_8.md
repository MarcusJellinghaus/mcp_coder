# Step 8 — Watcher helper modules into `jenkins_tools`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_8.md`)
only. The watch loop and `main` stay in `tools/jenkins_watch.py` until step 9. TDD:
update the tests first, then the code. Run the summary's checks, then commit.

## WHERE

- Move (`mcp__mcp-workspace__move_file`), then edit:
  `tools/jenkins_watch_output.py` → `src/mcp_coder/jenkins_tools/watch_output.py`,
  `tools/jenkins_watch_prs.py` → `watch_prs.py`,
  `tools/jenkins_watch_labels.py` → `watch_labels.py`,
  `tools/jenkins_watch_since.py` → `watch_since.py`,
  `tools/jenkins_watch_issues.py` → `watch_issues.py`
- Modified: `tools/jenkins_watch.py` (imports from `mcp_coder.jenkins_tools.watch_*`),
  `docs/repository-setup/internal.md` (watcher row names the helper modules),
  `vulture_whitelist.py` (temporary entries, see HOW)
- Tests (stay in `tests/tools` until step 9, imports only):
  `test_jenkins_watch*.py` except `test_jenkins_watch_follow.py`

## WHAT

- `watch_labels.py`: rename `log_filename` → `watch_log_filename` (same format:
  `jenkins_log_<issue>_<step>_<number>_<time>.txt`); `SECTION_START` / `SECTION_END`
  regexes built from the markers; `BUILD_NAME` built from `LABEL_SEPARATOR`;
  `inspect_log` writes through `save_log`.
- `watch_since.py`: `GROUP_NAME` built from `LABEL_SEPARATOR`; keeps `look_back`,
  `since_arg`, `build_name`, `configured_executor_job`. `look_back` keeps its own
  `b.display_name == f"#{b.number}"` test (the "N unnamed running build(s)" count must not change).
- `watch_issues.py`: `issue_pattern` and `combined_pattern` built from `LABEL_SEPARATOR`.

## HOW

- Intra-package imports become relative (`from .watch_labels import ...`); remove the
  sibling-import comments and `# type: ignore` / `# pylint: disable=import-error`.
- Interpolate the constants literally — never `re.escape(LABEL_SEPARATOR)`: `" - "` has
  no special meaning outside a character class, and `issue_pattern(...).pattern` is printed
  (`watching  - #43 -  in …`). Each regex keeps its semantics (`BUILD_NAME` unanchored for
  `search`; `GROUP_NAME` anchored with a lazy repo group).
- Markers: `SECTION_START = re.compile(rf"^{_TS}{re.escape(SECTION_START_MARKER)}\s+=+\s*$")`,
  same for the end marker (escaping is harmless here: the markers are not printed).
- `inspect_log`: `save_log(target, text)` replaces `target.write_text(..., newline="")`
  (keep `log_dir.mkdir(...)`).
- Module docstrings: replace `tools/jenkins_watch.py` with "the watcher"
  (`mcp_coder.jenkins_tools.watch` after step 9) and "Never import jenkins_watch here"
  with "Never import watch here".
- `tools/jenkins_watch.py`: import the helpers from `mcp_coder.jenkins_tools.watch_*`;
  `jenkins_watch_output.positive_float` → `watch_output.positive_float`.
- Add `Returns:` sections where `DOC201` asks.
- Vulture (keeps this step green): until step 9 the watch loop and `main` stay in
  `tools/jenkins_watch.py`, which vulture does not scan, and a
  `monkeypatch.setattr(..., "<name>", ...)` string is no use for vulture. Add a temporary
  `vulture_whitelist.py` entry for `configured_executor_job` (its only caller is
  `tools/jenkins_watch.py`; the test at `tests/tools/test_jenkins_watch.py:603` only
  patches it by string) and for every other helper moved in this step that vulture
  reports because its only caller is still under `tools/`. Group them under one comment:
  `# TEMPORARY (removed in step 9): watcher helpers whose only caller is tools/jenkins_watch.py`.
- `internal.md` watcher row: helper modules named as
  `mcp_coder.jenkins_tools.watch_issues` / `watch_labels` / `watch_prs` / `watch_since` / `watch_output`.

## ALGORITHM

```
SEP = LABEL_SEPARATOR
BUILD_NAME = re.compile(rf"{SEP}#(?P<issue>\d+){SEP}(?P<step>.+){SEP}#\d+$")
GROUP_NAME = re.compile(rf"^(?P<repo>.+?){SEP}#(?P<issue>\d+){SEP}.+{SEP}#\d+$")
issue_pattern: prefix = f"^{re.escape(repo)}" if repo else ""; re.compile(f"{prefix}{SEP}#{issue}{SEP}")
combined_pattern: alternatives f"{re.escape(prefix)}{SEP}#{issue}"; re.compile(rf"^(?:{'|'.join(alts)}){SEP}")
```

## DATA

The compiled `.pattern` strings of `BUILD_NAME`, `GROUP_NAME`, `issue_pattern(43, "repo")`
and `combined_pattern(...)` are identical to today's.

## Tests (first)

- Replace `importlib.import_module("jenkins_watch_labels" | "jenkins_watch_issues" |
  "jenkins_watch_prs" | "jenkins_watch_since")` with
  `from mcp_coder.jenkins_tools import watch_labels as labels` (keep the local alias names
  the tests use); `jenkins_watch` itself is still imported via `importlib` (tools/ on `sys.path`).
- `test_log_filename` → calls `labels.watch_log_filename`.
- Add pattern-identity asserts: `issue_pattern(43, "repo").pattern == "^repo - #43 - "`,
  `issue_pattern(43, None).pattern == " - #43 - "`, and today's literal `GROUP_NAME.pattern`
  / `BUILD_NAME.pattern`.
- All existing watcher tests stay green (`monkeypatch.setattr` on the module objects
  keeps working).

## Commit

`refactor(jenkins_tools): move the watcher helper modules into src`
