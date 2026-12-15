# Step 7 — Single-issue mode: builds, saved logs, stuck, waiting, stalled, heartbeat, label results

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_7.md`. Implement only this step, test first: write the scenario tests of the contract section "Single issue (issue)" of `docs/hub/watch-contract.md` (plus WC-11, WC-12, WC-14 and the engine side of WC-39), then extend the watch package from step 6. Reuse the harness in `tests/hub/core/watch/harness.py`. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/builds.py` (new)
- `src/mcp_coder/hub/core/watch/labels.py`, `step.py` (extend)
- `tests/hub/core/watch/test_scenarios_issue.py` (new)
- `tests/hub/core/watch/test_scenarios_start.py` (extend: WC-11, WC-14)

## WHAT

```python
# watch/builds.py
def new_finished(snapshot: HubSnapshot, seen: set[tuple[str, int]],
                 keys: Callable[[IssueKey], bool]) -> list[FinishedBuild]
    """FINISHED_BUILDS entries of watched keys not seen before; marks them seen."""

def build_lines(previous: Mapping[tuple[str, int], str], builds: Sequence[BuildInfo]) -> list[str]
    """describe() of each build that is new or changed status (job path, number)."""

def failed_log_lines(finished: FinishedBuild, cache: LogCache, log_dir: Path,
                     label_line: str | None, saved_at: datetime) -> list[str]
    """Copy the cached log byte for byte to log_dir, return the log: block (scrubbed)."""

def stalled_lines(build: BuildInfo, tail: LogTail, log_dir: Path,
                  minutes: int, saved_at: datetime) -> list[str]
    """'no new log output for <N> min: <build line>' text and the saved 20-line tail line."""

# watch/labels.py
def label_result(cell: WhoseTurn) -> tuple[str, str] | None
    """(result name, detail) of a WHOSE_TURN cell; None for keep_watching."""
def waiting_text(mismatch: MismatchResult, launch_bot_on: bool) -> str
    """'<reason>[; Launch bot off: dispatch only by the scheduled job]'."""
```

## HOW

- Build lines come from `BUILD_LIST` builds of watched keys (`build_issue` from `sources/jenkins.py`); status per `(job_path, number)` is remembered between steps.
- `problem` comes from `FINISHED_BUILDS` (`PROBLEM_STATUSES`), deduplicated by `(job_path, number)`, not from the row diff (a dropped snapshot must not lose a failure). The `  label: <from> → <to>` line prints for every new finished build with `log_label`; `<from>` is the row's last printed status.
- Failed-build log: `cache.path(job_path, number)`; when the file exists, `shutil.copyfile` it to `log_dir / watch_log_filename(number, display_name, saved_at)` (byte for byte) and print `log_block(text, target, clean=scrub_text)`: `header`, the watch's own `  label:` line, then `lines`. Missing file → `  log download failed: not in the log cache`. No log for builds that ended before start (WX-28) — `FINISHED_BUILDS` already excludes them.
- Stalled: `JENKINS_CELL.log_tail.quiet_since` set → stalled line, tail lines passed through `scrub_text`, saved with `save_log`, `  log: <path> (last 20 lines, not scanned)`, then `RESULT: stalled`.
- Heartbeat: a watched build running for `--report` since start → `still <build line>`, `RESULT: heartbeat`; no log block.
- Stuck: `MISMATCH` kind `M1`/`M2`/`M3` → `RESULT: stuck <label> (<reason>)`. Kind `waiting` → `waiting: <text>` once per change of the text, never a result; launch bot on = row repo in `snapshot.launch_repos.get("bot", ())`.
- Label results (`WHOSE_TURN`) only after a new issue read and while the row has no running build; `problem` wins. Two consecutive reads without a status label are needed for `your-turn none` (WX-03). `next: <commands>` (from `StatusInfo.commands`) before a `your-turn` with one status label, no ignore label, no PR reason. `PR created` after a GitHub-read `label:` line whose label has `bots_follow_up`. Closed issue → `done closed`; merged label → `done <label>`.
- Mode `issue`, `status-10` (keep_watching with `bots_follow_up`): unchanged for `IDLE_MINUTES` → `RESULT: your-turn status-10:pr-created` (no `next:`); if then an unnamed running build waits on the repo's job → `executor build waits for an agent; timer restarted`.

## ALGORITHM (per step after start)

```
for build line changes of watched builds: print
for f in new_finished(...): print "  label:" / failed log block; collect problem keys
if problem keys: RESULT problem (named entries)                     # wins over labels
for rows: stalled → RESULT stalled; heartbeat due → RESULT heartbeat; MISMATCH M1-3 → RESULT stuck
waiting lines (once per text); status-10 IDLE timer (mode issue)
label results after a new read and no running build; else idle timer
```

## DATA

- `FinishedBuild` (from `sources/jenkins.py`): `key`, `build`, `log_label`, `excerpt`.
- Saved file names: `jenkins_log_<issue>_<step>_<n>_<YYYY-MM-DD_HH-MM-SS>.txt` in `--log-dir`.

## Tests (write first)

`test_scenarios_issue.py`: WC-12 and WC-18 … WC-38, WC-89, WC-90, WC-91 (live session from the harness's fake `sessions` source), each asserting the normalised lines and exit code of its contract row. Also here:
- WC-11 and WC-14 (moved from step 6; they need the build lines of this step) in `test_scenarios_start.py`.
- WC-39 engine side: entry `Entry("", ("me/mcp_coder", 43))` at `status-07:code-review`, no build → `label: status-07:code-review`, `next: /implementation_review_supervisor`, `RESULT: your-turn status-07:code-review`, exit 0, no `note:` line. Step 8 tests the git-remote resolution of WC-39. WC-40's "byte for byte" check is also asserted here for WC-32: the saved file equals the cache file.
