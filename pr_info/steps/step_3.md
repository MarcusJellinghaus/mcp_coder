# Step 3 — Log block for a start-check `problem`

The start check's `newest …` line of a build that ended `failure`, `unstable`
or `aborted` is directly followed by that build's log block, in every mode
(`issue`, `issues`, `all`, `epic` — `EpicWatch` inherits `_start_check`). No
limit: one build per entry. See `pr_info/steps/summary.md` (design changes 3,
4, 6).

## LLM prompt

> Read `pr_info/steps/summary.md` and implement `pr_info/steps/step_3.md` only
> (steps 1–2 are done: `Watch._log_block` exists). Update and add the tests
> first, then the code. Do not touch the docs (step 4). One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/step.py`
- `tests/hub/core/watch/test_scenarios_start.py`
- `tests/hub/core/watch/test_scenarios_all.py`
- `tests/hub/core/watch/test_scenarios_issues.py`
- `tests/hub/core/watch/test_scenarios_epic.py`

## Tests first

An unscripted log is `""`, so the block is the header alone:
`  log: <saved name> (0 lines; no command section, whole log scanned; error 0, decision 0, warning 0)`
(reuse the `empty_block` helpers from step 2; add a `saved_name` /
`empty_block` helper to `test_scenarios_start.py`, which has none:
`jenkins_log_43_implement_7_<YYYY-MM-DD_HH-MM-SS>.txt` under `log_dir`).

Update:

- `test_scenarios_start.py` `test_wc01_…` (3 parameters): expect
  `NEWEST`, the block of #7, `[HH:MM:SS] label: status-06:implementing`,
  `[HH:MM:SS] RESULT: problem`. Replace `assert not log_dir.exists()` with: one
  saved file in `log_dir`.
- `test_scenarios_all.py` `test_wc01_…`: `newest` line, block of #7, `RESULT`.
- `test_scenarios_issues.py` `test_wc68_…`: block of #1 (issue 43) right after
  `newest failure #1`; `newest success #2` gets none. Replace
  `assert not log_dir.exists()` with: one saved file.

New:

1. `test_scenarios_start.py` `test_start_check_block_prints_the_log_label_change`:
   issue 43 read at `status-07:code-review`; build 7 `unstable`;
   `harness.jenkins.logs[(JOB, 7)] = "Successfully updated issue #43 label: status-06:implementing → status-07:code-review\n"`.
   Expect exactly:
   ```
   NEWEST.format(status="unstable")
   "  log: <saved #7> (1 lines; no command section, whole log scanned; error 0, decision 1, warning 0)"
   "  label: status-06:implementing → status-07:code-review"
   "       1: Successfully updated issue #43 label: status-06:implementing → status-07:code-review"
   "[HH:MM:SS] label: status-07:code-review"
   "[HH:MM:SS] RESULT: problem"
   ```
   The GitHub-read `label:` line still prints: the block's `label:` line is
   independent of it (summary, design change 4).
2. `test_scenarios_epic.py` `test_start_check_problem_prints_the_log_block`:
   `set_epic(harness)`; 43 at `IMPL`, 44 at `PLAN_REVIEW`; builds
   `[make_build(1, status="failure", minutes_ago=40)]`; `harness.start()`;
   `harness.wait_for("EVENT: problem 43", LONG)`. Assert the line after
   `ts(f"newest {line43('failure')}")` is the block of #1 (issue 43), that
   `event("problem 43")` comes after it, and one saved file in `log_dir`.
   (Assert by position relative to the `newest` line: in epic mode the first
   read's `label:` line may print in an earlier step.)

Any other existing scenario whose newest build ended badly before start (no
`--since`, no `--watch-only`) now prints a block after its `newest` line:
update its expected lines only by inserting that block.

## WHAT / HOW

### `step.py` — `Watch._start_check`

ALGORITHM (inside the existing loop):
```
out.say(f"newest {describe(top)}")
if top.status in PROBLEM_STATUSES:
    self._log_block(out, top)       # right after the newest line (issue decision 6)
    problems.append(entry)
```
Docstring of `_start_check`: a build with a bad end gets its `log:` block
right after its `newest` line. Module docstring: the start check's `newest`
lines with their `log:` blocks.

## DATA

No new data. The block lines are those of `fetched_log_lines` (step 2).

## Done when

The updated and new tests pass, and the other `tests/hub/core/watch/` tests
still pass.
