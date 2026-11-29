# Step 19: `tools/jenkins_watch.py` — recognise the OUTPUT line format

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_19.md`.
Tests first (extend `tests/tools/test_jenkins_watch.py`), then
`tools/jenkins_watch.py` and `tools/jenkins_status_check.md`. Tracebacks are
not in an OUTPUT log, so tests must not rely on them. Run the checks listed in
the summary (mypy and pylint also run on `tools/`); one commit.

## WHERE

- `tools/jenkins_watch.py`
- `tools/jenkins_status_check.md`
- `tests/tools/test_jenkins_watch.py`

## WHAT

```python
# Optional Timestamper prefix, e.g. "[10:00:00] " or "[2026-11-29T10:00:00.123Z] ".
_TS = r"(?:\[[0-9][0-9:.TZ+-]*\] ?)?"

IGNORED = re.compile(rf"^{_TS}\[Text Finder\]")  # replaces IGNORED_PREFIX
SECTION_START = re.compile(rf"^{_TS}command execution\s+=+\s*$")
SECTION_END = re.compile(rf"^{_TS}archive after execution\s+=+\s*$")
LOG_PATTERNS = (
    ("error", re.compile(
        rf" - (ERROR|CRITICAL) - |^{_TS}(ERROR|CRITICAL):|Traceback \(most recent call last\)")),
    ("decision", re.compile(
        r"Blocked marker found:|REVIEW HANDED OFF| - Reason: "
        rf"|^{_TS}WARNING: Reason: |Successfully updated issue #\d+ label:"
        rf"|Updated issue #\d+ to |Skipped set-status|Workflow failed|^{_TS}Finished: ")),
    ("warning", re.compile(rf" - WARNING - |^{_TS}WARNING: ")),
)
```

## HOW

- `scan_log`: `if IGNORED.match(text): continue` instead of `text.startswith(IGNORED_PREFIX)`.
- Decision patterns stay before warning patterns (first match wins), so the
  hand-off reason `WARNING: Reason: …` is a decision.
- `tools/jenkins_status_check.md`: the `unstable` definition (today "a
  ` - WARNING - ` line was logged") becomes "a WARNING line was logged
  (` - WARNING - ` at INFO, `WARNING: ` at the line start at OUTPUT)".

## ALGORITHM

None beyond the patterns.

## DATA

`LogMatch` unchanged.

## Tests (`tests/tools/test_jenkins_watch.py`)

Parametrise over both formats, with and without a `[10:00:00] ` prefix:

- `WARNING: something` / `… - mod - WARNING - something` → `warning`.
- `WARNING: Reason: 5 rounds without converging` / `… - WARNING - Reason: …` → `decision`.
- `ERROR: x`, `CRITICAL: x`, `… - ERROR - x` → `error`.
- `[Text Finder] … - ERROR - …` and `[10:00:00] [Text Finder] …` → ignored.
- `command execution =====` and `archive after execution =====` with a prefix → `command_section` finds them.
- `Finished: SUCCESS` with a prefix → `decision`.
- A plain OUTPUT line such as `Implement step 2/15: title` → no match.
