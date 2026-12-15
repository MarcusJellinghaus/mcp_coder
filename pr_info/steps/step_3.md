# Step 3 — Log excerpt, shared limits and `PROBLEM_STATUSES` in `jenkins_operations`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 3** as described in
`pr_info/steps/step_3.md`. Steps 1–2 (scanner rules) are done. Write the tests first,
then the code. Only touch the files listed under WHERE. One commit for this step.

## WHERE

- `src/mcp_coder/jenkins_operations/console_log.py`
- `src/mcp_coder/jenkins_operations/builds.py`
- `src/mcp_coder/jenkins_tools/watch_labels.py`
- `src/mcp_coder/jenkins_tools/watch.py`
- `tests/jenkins_operations/test_console_log.py`
- `tests/jenkins_tools/test_watch_labels.py`

## WHAT

In `console_log.py`:

```python
MAX_PRINTED_MATCHES = 25          # moved from watch_labels.py
MAX_WARNING_WIDTH = 200           # moved from watch_labels.py (keep its comment)

@dataclass(frozen=True)
class LogExcerpt:
    """The matched lines of a log, as the watcher prints them."""
    matches: tuple[LogMatch, ...]   # at most MAX_PRINTED_MATCHES; warnings cut
    total: int                      # all matches, before the cap

def log_excerpt(matches: Sequence[LogMatch]) -> LogExcerpt: ...
def read_log(text: str) -> tuple[str | None, LogExcerpt]: ...
def log_label(text: str) -> str | None:   # now: return read_log(text)[0]
```

In `builds.py`:

```python
PROBLEM_STATUSES = frozenset({"failure", "unstable", "aborted"})
"""Build results that mean something went wrong (watch, hub)."""
```

## HOW

- `watch_labels.py`: delete the two constants. `inspect_log` (lines 110-116) prints
  through `log_excerpt` instead of its hand-written cap and cut:
  `excerpt = log_excerpt(matches)`; print each of `excerpt.matches` as
  `  {line_number:>6}: {text}`; when `excerpt.total > len(excerpt.matches)`, print
  `  ... {excerpt.total - len(excerpt.matches)} more, see the log file`. Import
  `log_excerpt` from `mcp_coder.jenkins_operations.console_log`; the two limits are
  no longer needed in `watch_labels.py`. The printed output must not change.
- `watch.py`: delete the local `PROBLEM_STATUSES`, import it from
  `mcp_coder.jenkins_operations.builds` (the name stays available in `watch`).
- `read_log` is the only place that runs `command_section` + `scan_log` for the
  label; `log_label` delegates to it (one scan, decision 5).

## ALGORITHM

```
log_excerpt(matches):
    shown = [replace(m, text=m.text[:MAX_WARNING_WIDTH]) if m.kind == "warning" else m
             for m in matches[:MAX_PRINTED_MATCHES]]
    return LogExcerpt(tuple(shown), len(matches))
read_log(text):
    section = command_section(text)
    matches = scan_log(text, *section) if section else scan_log(text)
    change = label_change(matches)
    return (new_label(change) if change else None), log_excerpt(matches)
```

## DATA

`read_log` → `(label | None, LogExcerpt)`. An excerpt with no matches is
`LogExcerpt((), 0)`.

## Tests (write first, in `test_console_log.py`, inline log text)

- With a command section (`EXECUTOR_LOG`): only the section's matches; `total`
  matches their count.
- Without a command section: the whole log is scanned.
- No matches → `LogExcerpt((), 0)`.
- An `unstable` build log whose only match is a long `WARNING: …` line → one
  `warning` match cut to `MAX_WARNING_WIDTH`; an `error` line of the same length is
  not cut.
- More than `MAX_PRINTED_MATCHES` matches → 25 kept, `total` is the full count.
- `read_log(LABEL_LOG)[0] == log_label(LABEL_LOG)` for a label-change log.

In `tests/jenkins_tools/test_watch_labels.py`:

- `inspect_log` on a log with 27 error lines prints exactly 25 match lines and
  `  ... 2 more, see the log file` (no test covers this line today).
- Existing `inspect_log` tests (warning cut at 200, errors in full) stay unchanged.
