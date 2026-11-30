# Step 5 — Watcher: results from the log label

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`). Implement only
> this step in `tools/jenkins_watch.py`: tests first, then the loop changes. No GitHub yet
> (step 6). Run pylint, pytest (fast unit tests) and mypy as described in
> `.claude/CLAUDE.md`; all must pass. Format, then make one commit.

## WHERE

- `tools/jenkins_watch.py`
- `tests/tools/test_jenkins_watch.py`

## WHAT

- `Options`: new field `issue: int | None = None`; `main` sets it from `--issue`.
- `watch()` signature unchanged in this step. Inside: `labels: Labels = load_labels()`.
- Nested helpers in `watch()`:

```python
def inspect(build: BuildInfo) -> str | None          # label of the build's log (step 2)
def result(name: str, detail: str = "") -> str        # unchanged: "RESULT: {name}{detail}"
def finish(decision: tuple[str | None, str], status: list[str],
           ignored: list[str] | None = None, suffix: str = "") -> str | None
    # name None -> None; for your-turn print "next: ..." (next_commands(labels, status, ignored))
    # when not None; then return result(name, f" {detail}{suffix}")
```

- Import from the helper: `Labels`, `build_end`, `decide`, `load_labels`, `next_commands`.

## ALGORITHM

Issue mode (`options.issue is not None`) keeps `log_label`, `log_end`:

```
first check (not watch_only, newest finished):
    label = inspect(newest)                       # now also on success
    if newest.status in PROBLEM_STATUSES: return result("problem")
    on_finished([(newest, label)])  -> may return a result
each poll: finished = [(b, inspect(b)) for b in changed if b.status != "running"]
    if any problem status in changed: return result("problem")      # problem wins
    on_finished(finished)  -> may return a result
```

`on_finished(pairs)` (pairs newest first, as `changed_builds` lists them):

```
issue mode:  newest pair with a label -> log_label, log_end = label, build_end(build)
             if log_label: return finish(decide(labels, [log_label]), [log_label])
all builds:  for build, label in pairs with a label:
                 if labels.workflow.get(label, {}).get("failure"):
                     return finish(("your-turn", label), [label], suffix=f"; #{build.number} {build.display_name}")
                 say(f"label {label}: #{build.number} {build.display_name}")
```

`problem` stays checked before any label result. Without a decisive label the loop runs on
as today (`idle` after `--idle`, `stalled`, `heartbeat`, `jenkins-error` unchanged).

## Tests (`test_jenkins_watch.py`; `run_watch` gets `issue: int | None = None`)

Use a log line `"x - INFO - Successfully updated issue #43 label: status-06:implementing → status-07:code-review"`.

- issue mode, build running → success, log ends on 07 → `your-turn`; output has
  `next: /implementation_review_supervisor` right before `RESULT: your-turn status-07:code-review`
- log ends on 06 → `idle`
- `unstable` build whose log ends on 07 → `problem`
- first check: newest success ending on 04 → `your-turn`; same with `watch_only=True` → `idle`
- log ends on `status-99:merged` → `done`
- all builds: log ends on 07 → `idle` (prints `label status-07:code-review: #1 ...`);
  log ends on `status-06f:implementing-failed` → `your-turn`, RESULT line ends
  `; #1 repo - #43 - implement - #1`
- replace the assertion in `test_newest_build_succeeded_keeps_watching`:
  `client.get_console_output.assert_called_once_with("Windows-Agents/Executor", 1)`
- `test_every_watch_result_exits_0`: add `"your-turn"`, `"done"`, `"stuck"`

## DATA

`watch()` still returns the bare result name; `main` exits 3 only for `jenkins-error`.
