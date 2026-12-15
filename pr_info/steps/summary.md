# Summary — #1872 feat(hub): show a failed build's reason in Details

## Goal

For a build that ended `failure`, `unstable` or `aborted`, the hub keeps the matched
lines of its console log (errors, decisions, warnings) and shows them in **Details…**
(`row_details_text`) and, in a one-line form, in the **Jenkins cell tooltip**.
No new Jenkins requests: the excerpt is computed from the same log text the hub
already reads for `log_label`.

The shared scanner (`jenkins_operations/console_log.py::scan_log`) learns two rules
first, so the reason is in the excerpt at all:

- **Decision 9 — traceback exception line:** after a whole-line
  `Traceback (most recent call last):`, the first non-indented line is reported as
  `error` when it is exception-shaped (`ValueError: …`).
- **Decision 10 — multi-line `ERROR:` / `CRITICAL:` messages:** up to 5 following
  plain lines are reported as `error` continuation lines, until a `LOG_PATTERNS`
  match or a stop-list line.

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Architectural / design changes

1. **One scan, two results** (`jenkins_operations/console_log.py`).
   `read_log(text) -> (label, LogExcerpt)` runs `command_section` + `scan_log` once;
   `log_label(text)` becomes `read_log(text)[0]`. `LogExcerpt(matches, total)` holds
   at most `MAX_PRINTED_MATCHES` (25) matches, warnings cut at `MAX_WARNING_WIDTH`
   (200), and the uncapped count. The two limits move here from
   `jenkins_tools/watch_labels.py`; `inspect_log` prints through `log_excerpt`
   (matches and the "... N more" count from `total`), so the cap and cut exist
   once. Its printed output is unchanged.
2. **Scanner state** (`scan_log`): one loop with two small pieces of state — a
   traceback-block flag and a continuation counter. Continuation never overrides a
   `LOG_PATTERNS` kind, so `log_label` / `label_change` are unaffected. Text Finder
   lines (`IGNORED`) stay skipped first, as today. Indented lines inside a traceback
   block are still classified by `LOG_PATTERNS` (only the exception line is added).
3. **Problem results shared** — `PROBLEM_STATUSES` moves from
   `jenkins_tools/watch.py` to `jenkins_operations/builds.py` (the hub may not import
   `jenkins_tools`); `watch.py` imports it from there.
4. **Storage follows the `log_label` pattern** (`hub/core/sources/jenkins.py`,
   `hub/core/memory.py`):
   - `FinishedBuild.excerpt: LogExcerpt | None = None` — set only for a build whose
     status is in `PROBLEM_STATUSES`; its lines are scrubbed (`scrub_text`) once,
     here, so every reader gets redacted text.
   - `RowMemory.build_excerpt: BuildExcerpt | None` with
     `BuildExcerpt(build: BuildKey, excerpt: LogExcerpt)`. Written by
     `excerpt_update(new)` only when the key's newest new finished build has an
     excerpt; composed with `_compose` after `last_build` and `pending_update`.
     Never cleared: a stale excerpt cannot show, because its `BuildKey` will not
     match a newer build. Memory is not persisted (no excerpt after a hub restart).
5. **Redaction reachable from core** — `scrub_text` and its regexes move from
   `hub/core/diagnostics.py` to a new `hub/core/redaction.py` (nothing in
   `hub/core` may import `diagnostics`), as a pure move with `move_symbol` in its
   own step; its tests move to `tests/hub/core/test_redaction.py`. `diagnostics`
   imports it only for `clean` and drops it from `__all__` (no re-export).
6. **Cell carries the excerpt** — `JenkinsCell.excerpt: LogExcerpt | None = None`,
   set by the `jenkins_cell` contributor when the stored `BuildKey` equals
   `(build.job_path, build.number)` of the build it shows. The source stores only
   problem builds, and a finished build's result never changes, so the key match
   implies the result is in the set (decision 4).
7. **Display reads only `JENKINS_CELL`**:
   - `row_details_text` appends `Jenkins log (#N, <result>):`, lines
     `{line_number:>6}: text`, `… K more` when capped, or
     `no error, warning or decision lines`, then the console URL (`console_url`).
   - `jenkins_tooltip` appends one `log: …` line: first `error` match, else first
     match, traceback header lines skipped, Timestamper prefix stripped
     (`strip_timestamp`), cut at 150 characters, `(+N more)`.
8. **Unchanged:** the diagnostics export, Jenkins requests, `log_label` results,
   existing test expectations in `test_console_log.py`, `test_watch_labels.py`,
   `test_watch.py`. The watcher's `inspect_log` prints the new `error` lines
   (accepted by the issue).

## Files

### Created
- `src/mcp_coder/hub/core/redaction.py` — `scrub_text` (moved)
- `tests/hub/core/test_redaction.py` — the `scrub_text` tests (moved)

### Modified
- `src/mcp_coder/jenkins_operations/console_log.py` — scanner rules, `strip_timestamp`,
  `TRACEBACK_HEADER`, `LogExcerpt`, `log_excerpt`, `read_log`, limits
- `src/mcp_coder/jenkins_operations/builds.py` — `PROBLEM_STATUSES`
- `src/mcp_coder/jenkins_tools/watch.py` — imports `PROBLEM_STATUSES`
- `src/mcp_coder/jenkins_tools/watch_labels.py` — `inspect_log` prints through
  `log_excerpt`; limits removed
- `src/mcp_coder/hub/core/diagnostics.py` — `scrub_text` moved out (imported for
  `clean`, not in `__all__`); Details section
- `src/mcp_coder/hub/core/memory.py` — `BuildExcerpt`, `RowMemory.build_excerpt`
- `src/mcp_coder/hub/core/sources/jenkins.py` — `FinishedBuild.excerpt`, `_read_log`,
  `excerpt_update`
- `src/mcp_coder/hub/core/assess/jenkins_cell.py` — `JenkinsCell.excerpt`
- `src/mcp_coder/hub/core/columns/jenkins.py` — tooltip `log:` line
- `docs/hub/data-model.md`, `docs/hub/data-inventory/jenkins.md`,
  `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/architecture.md`
- Tests: `tests/jenkins_operations/test_console_log.py`,
  `tests/jenkins_tools/test_watch_labels.py`,
  `tests/hub/core/sources/test_jenkins_finished.py`,
  `tests/hub/core/assess/test_jenkins_cell.py`, `tests/hub/core/test_diagnostics.py`,
  `tests/hub/core/columns/test_jenkins.py`

## Steps (one commit each)

1. Scanner: traceback exception line (decision 9) — `step_1.md`
2. Scanner: multi-line `ERROR:` continuation (decision 10) — `step_2.md`
3. Excerpt + shared limits + `PROBLEM_STATUSES` in `jenkins_operations` — `step_3.md`
4. Move `scrub_text` to `hub/core/redaction.py` (pure move, `move_symbol`) — `step_4.md`
5. Hub storage: `FinishedBuild.excerpt`, `RowMemory.build_excerpt` — `step_5.md`
6. `jenkins_cell` contributor sets `JenkinsCell.excerpt` — `step_6.md`
7. Details… section — `step_7.md`
8. Jenkins tooltip `log:` line + docs — `step_8.md`
