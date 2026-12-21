# Step 2 — Log blocks for `--since` findings

Each `unresolved …` line of the newest `FINDING_LOGS` (5) findings is directly
followed by its log block; the rest print bare, then one info line. Modes
`all`, `issues` and `epic`. See `pr_info/steps/summary.md` (design changes 3–6).

## LLM prompt

> Read `pr_info/steps/summary.md` and implement `pr_info/steps/step_2.md` only
> (step 1 is done: `WatchBase.fetch_log`, `save_and_scan`). Update and add the
> tests first, then the code. Do not touch the start check (step 3) or the docs
> (step 4). One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/builds.py`
- `src/mcp_coder/hub/core/watch/since.py`
- `src/mcp_coder/hub/core/watch/step.py`
- `src/mcp_coder/hub/core/watch/epic_watch.py`
- `tests/hub/core/watch/test_scenarios_all.py`
- `tests/hub/core/watch/test_scenarios_issues.py`
- `tests/hub/core/watch/test_scenarios_epic.py`

## Tests first

`FakeJenkins` returns `""` for an unscripted log, so an unscripted finding's
block is its header alone:
`  log: <saved name> (0 lines; no command section, whole log scanned; error 0, decision 0, warning 0)`.
Add a small module-level helper per test module, e.g.
`empty_block(log_dir, number, issue)` returning that line built from the
module's existing `saved_name` helper (argument order differs per module:
`test_scenarios_all.saved_name(log_dir, number, issue)`,
`test_scenarios_issues.saved_name(log_dir, issue, number)`,
`epic_helpers.saved_name(log_dir, issue, number)`).

Update (insert the block line right after each `unresolved` line):

- `test_scenarios_all.py`:
  - `test_wc44_since_reports_unresolved_failures` (both parameters): block of #11
    (issue 44) after its line, block of #10 (issue 43) after its line.
  - `test_wc92_…`: block of #11 (issue 43). `test_wc93_…` and `test_wc94_…`: block
    of #10 (issue 43).
- `test_scenarios_issues.py` `test_wc62_…`: block of #1 (issue 43) and of #2
  (issue 12, `other - #12 - implement - #2` → `jenkins_log_12_implement_2_…`).
- `test_scenarios_epic.py` `test_wc78_…`: blocks of #1 (43) and #2 (44) after
  their `unresolved` lines, before both `EVENT: unresolved` lines.

New in `test_scenarios_all.py`:

1. `test_since_finding_block_prints_the_log_label_change`: `since=120.0`; build
   `make_build(10, status="failure", minutes_ago=40, minutes=10)`;
   `harness.jenkins.logs[(JOB, 10)] = label_log(IMPL, REVIEW)`. Expect exactly:
   ```
   ts(f"unresolved mcp_coder #43: {JOB} #10 failure")
   f"  log: {saved_name(log_dir, 10)} (1 lines; no command section, whole log scanned; error 0, decision 1, warning 0)"
   f"  label: {IMPL} → {REVIEW}"
   f"       1: Successfully updated issue #43 label: {IMPL} → {REVIEW}"
   ts(f"RESULT: unresolved 1{LISTED}")
   ```
   Also: the one saved file holds the log text; `watch_follow.EVENT` matches the
   `  label:` line and not the `  log:` / match lines.
2. `test_since_limits_the_log_blocks`: 7 failures,
   `make_build(n, status="failure", issue=100 + n, minutes_ago=60 - n, minutes=1)`
   for `n` in 1..7 (newest = #7). Expect: `unresolved mcp_coder #107 … #7`, its
   block, … down to `#103` with block, then `#102` and `#101` bare, then
   `ts("look-back: 2 older finding(s) without a log block")`,
   `ts(f"RESULT: unresolved 7{LISTED}")`. `log_dir` holds 5 files.
3. `test_since_failed_download_still_prints_the_finding`, parametrised over
   `JenkinsError("boom")` and `ValueError("Jenkins not configured")`: one
   failure #10; before `harness.start()` set `harness.watch.fetch_log` to a
   function raising that exception. Expect
   `[unresolved line, f"  log download failed: {exc}", RESULT line]` and no
   `log_dir`.

## WHAT / HOW

### `builds.py`

```python
def _download_failed(exc: Exception) -> str: ...   # widened from OSError

def fetched_log_lines(
    build: BuildInfo,
    cache: LogCache,
    fetch: LogFetch,
    log_dir: Path,
    saved_at: datetime,
) -> list[str]:
    """Read a finished build's log through the cache (downloading it on a miss),
    save and scan it; return its ``log:`` block.

    Returns:
        The header, ``  label: <change>`` when the log changes a label (the log's
        own record, scrubbed), and the match lines; on a failed download, save
        or missing Jenkins config the ``log download failed`` line alone.
    """
```

ALGORITHM:
```
try:
    text = cache.get(build.job_path, build.number, True, fetch)
    block = save_and_scan(build, text, log_dir, saved_at)
except (JenkinsError, OSError, ValueError) as exc:
    return [_download_failed(exc)]
label = [f"  label: {scrub_text(block.change)}"] if block.change else []
return [block.header, *label, *block.lines]
```
Import `JenkinsError` from `mcp_coder.jenkins_operations.client_base`.

### `since.py`

```python
FINDING_LOGS = 5
"""The newest findings whose log the watch downloads and prints; the rest print bare."""
```
Module docstring: replace "without any log read" — the look-back decides from
build statuses only; the watch then downloads the logs of the newest
`FINDING_LOGS` findings as it prints them.

### `step.py` (`Watch`)

```python
def _log_block(self, out: Out, build: BuildInfo) -> None:
    """Print the ``log:`` block of a finished build, downloading its log if needed."""
    out.lines.extend(fetched_log_lines(build, self.log_cache, self.fetch_log,
                                       self.options.log_dir, out.now.astimezone()))

def _finding_lines(self, out: Out) -> None:
    """Print each ``unresolved`` line; the newest ``FINDING_LOGS`` with their block."""
```
ALGORITHM `_finding_lines`:
```
findings = self._state.findings
for n, finding in enumerate(findings):
    out.say(self._finding_line(finding))
    if n < FINDING_LOGS: self._log_block(out, finding.build)
if (rest := len(findings) - FINDING_LOGS) > 0:
    out.say(f"look-back: {rest} older finding(s) without a log block")
```
`Watch._open`: replace the `for finding in state.findings: out.say(...)` loop
with `self._finding_lines(out)`.
Module docstring: the `unresolved` lines are each followed by their `log:` block.

### `epic_watch.py`

`EpicWatch._open`: replace the first loop (`out.say(self._finding_line(...))`)
with `self._finding_lines(out)`; the `EVENT: unresolved` loop stays after it.

## DATA

`fetched_log_lines` → `list[str]` (no timestamps): header, optional
`  label:` line, match lines (`  <n right-aligned in 6>: <text>`, optional
`  ... <n> more, see the log file`), or `["  log download failed: <error>"]`.

## Done when

The updated and new tests pass, and the other `tests/hub/core/watch/` tests
still pass.
