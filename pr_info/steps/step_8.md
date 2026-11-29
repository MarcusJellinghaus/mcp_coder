# Step 8: `implement` — `Tracker:` line, earlier steps, progress table levels

## LLM prompt

Read `pr_info/steps/summary.md` (sections "One tracker scan" and "Shared lines
get a level argument"), then implement `pr_info/steps/step_8.md`. Tests first
(extend `tests/workflows/implement/test_output_lines.py`), then the code. The
new tracker reads never fail the run. Run the checks listed in the summary;
one commit.

## WHERE

- `src/mcp_coder/workflows/implement/task_tracker_prep.py` (`log_progress_summary`)
- `src/mcp_coder/workflows/implement/core.py`

## WHAT

```python
def log_progress_summary(project_dir: Path, level: int = logging.INFO) -> None: ...

# core.py (module-private)
def _log_tracker_overview(project_dir: Path) -> None:
    """Log the Tracker: counts and one line per step done before this run."""
```

## HOW

- `log_progress_summary`: every `logger.info(...)` → `logger.log(level, ...)`;
  its `No step progress information available` and
  `Could not generate progress summary: …` lines are logged at `level` too
  (no longer WARNING).
- `core.body()` after `prepare_task_tracker`:
  - `log_progress_summary(project_dir)` (INFO, as today, start only);
  - `_log_tracker_overview(project_dir)`.
- After each task: `log_progress_summary(project_dir, logging.DEBUG)`.
- At the end (completed > 0 branch): drop `logger.info("\nFinal Progress:")`;
  `log_progress_summary(project_dir, logging.DEBUG)`.
- Keep the existing `progress.total` block (`get_step_progress`, loop cap) as is.

## ALGORITHM

```
try: states = get_step_states(str(project_dir / PR_INFO_DIR))
except Exception: logger.debug(...); return
if not states: return
done = [n for n, _, d in states if d]; total = len(states)
log OUTPUT "Tracker: {total} steps, {len(done)} done, {total-len(done)} open"
for n in done: log OUTPUT f"{implement_label((n, total))}: done in an earlier run"
```

## DATA

None returned.

## Tests

- Tracker with steps 1 done, 2–3 open → OUTPUT `Tracker: 3 steps, 1 done, 2 open`
  and `Implement step 1/3: done in an earlier run` (matches `SECTION_PATTERN`);
  `Tracker:` line does not match.
- Missing tracker → no exception, no `Tracker:` line.
- Run `run_implement_workflow` with mocks (see existing core tests) completing
  one task: no `TASK TRACKER PROGRESS SUMMARY` record at OUTPUT or above; at INFO
  it appears exactly once (the start); no `Final Progress:` record.
- `log_progress_summary(..., logging.DEBUG)` with no tracker logs its failure
  line at DEBUG, not WARNING.
