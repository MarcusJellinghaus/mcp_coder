# Step 6 — Watcher: GitHub check, quiet timer, `stuck`, `main` wiring

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`). Implement only
> this step: tests first (new file `tests/tools/test_jenkins_watch_github.py`), then the
> changes in `tools/jenkins_watch.py`. Keep `tools/jenkins_watch.py` below 600 lines. Run
> pylint, pytest (fast unit tests) and mypy as described in `.claude/CLAUDE.md`; all must
> pass. Format, then make one commit.

## WHERE

- `tools/jenkins_watch.py`
- Create `tests/tools/test_jenkins_watch_github.py`
- `tests/tools/test_jenkins_watch.py` (main-wiring tests only)

## WHAT

```python
COORDINATOR_IDLE_MINUTES = 10   # replaces --idle while the GitHub check works
GITHUB_READ_MINUTES = 5         # read while nothing runs; retry after a failed read

def watch(client, options, sleep=time.sleep, now=time.monotonic,
          github: GitHubCheck | None = None) -> str
```

New state in `watch()`: `github_ok = github is not None`, `last_read: IssueRead | None`,
`empty_reads = 0`, `shown: list[str] | None = None` (last status labels seen),
`next_read` (monotonic), `last_active` (existing).

Nested helpers:

```python
def read_github() -> None        # one read; updates github_ok / last_read / empty_reads / next_read
def check_labels() -> str | None # current_status + decide; replaces step 5's issue-mode decide
```

Import from the helper: `GitHubCheck`, `GitHubReadError`, `IssueRead`, `current_status`,
`github_setup`, `ignore_labels`, `status_labels`, `timeout_result`.

## ALGORITHM

`read_github`:

```
next_read = now() + GITHUB_READ_MINUTES * 60
try: last_read = github.read()
except GitHubReadError as e:
    if github_ok: say(f"GitHub check failed: {e}; watching the logs only, retrying every {GITHUB_READ_MINUTES} min")
    github_ok = False; return
if not github_ok: say("GitHub check works again")
github_ok = True
# Count only reads whose labels current_status used (passed the updated_at guard)
# and that had no status label; a lagging read, or one with a label, resets it.
empty_reads = empty_reads + 1 if current_status(log_label, log_end, last_read) == [] else 0
```

`check_labels`:

```
status = current_status(log_label, log_end, last_read)
closed = bool(last_read and last_read.closed); ignored = ignore_labels(labels, last_read.names) if last_read else []
if status is None and not (closed or ignored): return None                 # no label known
if status == [] and empty_reads < 2 and not (closed or ignored): return None  # dispatch gap
if status != shown: shown = status; last_active = now(); say(f"label: {','.join(status) or 'none'}")
    + if a status label has bots_follow_up: say("PR created")
return finish(decide(labels, status or [], closed, ignored), status or [], ignored)
```

(`finish` from step 5 passes `ignored` to `next_commands`. `check_labels` replaces the
issue-mode branch of step 5's `on_finished`: that branch now only sets `log_label` /
`log_end`, then the caller reads GitHub if due and calls `check_labels()`.)

When to read (`github` set):
- start: if nothing runs and not `watch_only` → read, also when `previous` is empty (no
  builds, so no first check); with a newest build the read comes before the first check's
  decision. Then `check_labels()` (may end the watch). Otherwise (`watch_only` or a build
  runs) `next_read = start + 5 min`
- after any build finishes (after `problem`): read only if `github_ok`, then **always**
  `check_labels()` — also when `github` is None or the check is failing, so the log-label
  results of step 5 stay; only the GitHub read depends on `github_ok`
- each loop turn: `now() >= next_read` and (`not running` or `not github_ok`) → read,
  then `check_labels()`

Two quiet checks, in different places:

`--idle` check — stays at the top of the loop, where it is today, unchanged except for
the guard; it is not moved into the `try`, so `idle` still fires during a Jenkins outage
and the existing idle timing tests keep passing:

```
if not (github_ok and shown) and now() - last_active >= options.idle * 60: return idle (unchanged)
```

GitHub timer — the only check that moves into the existing `try`, so a JenkinsError from
`github.waiting_build(client)` takes the existing failing-poll path. It runs at the end
of the poll, after `changed` is processed (problem / stalled / label results) and
`previous = current` is set:

```
if running(current): last_active = now()          # a build that just started resets it first
if github_ok and shown and now() - last_active >= COORDINATOR_IDLE_MINUTES * 60:
    if github.waiting_build(client): last_active = now(); say("executor build waits for an agent; timer restarted")
    else: return finish((timeout_result(labels, shown[0]), shown[0]), shown)
```

(Place the `changed` handling inside the `try` as needed so the timer can follow it; a
JenkinsError from `waiting_build` must not be caught anywhere else.)

`last_active` = latest of watch start, build activity (running builds, as today) and an
observed label change (set in `check_labels`). Timers use the monotonic clock only.

`main` (watch mode only, after the `--list` / `--inspect` branches):

```
github, note = github_setup(args.issue, args.repo)
if note: print(note, flush=True)
return 3 if watch(client, options, github=github) == "jenkins-error" else 0
```

`logging.disable(logging.ERROR)` (library WARNING/ERROR never follow `RESULT:`) goes in the
`if __name__ == "__main__":` block, before `sys.exit(main())` — **not** in `main()`. It is
process-global: in `main()` every test that calls `main()` would switch WARNING/ERROR
logging off for all later tests on the same xdist worker.

## Tests

`tests/tools/test_jenkins_watch_github.py` — import `build`, `client_listing`, `FakeClock`
from `tests.tools.test_jenkins_watch`; a `FakeGitHub` with `reads` (list of `IssueRead` or
`GitHubReadError`, last repeats), `waiting` (list of bool) and `executor_job`; `IssueRead`
built with `updated_at` relative to the build's end (`duration_ms` set on finished builds).

- log ends on 06, GitHub keeps 06 → `stuck status-06:implementing` after 10 min
- pickup unchanged 10 min → `stuck`; `waiting_build` True once → timer restarts, later `stuck`
- 10 → 91 via GitHub (`updated_at` newer) → `your-turn status-91:...`
- 10 unchanged → `your-turn status-10:pr-created` after 10 min, output has `PR created`
- closed → `done closed`; merged → `done`; unknown label → `your-turn`
- read with `updated_at` older than the log label's build end does not override 07 → `your-turn status-07...`
  (and does not override 06 → keeps watching)
- `Blocked` on the issue → `your-turn status-06:implementing (Blocked)`
- several status labels → `your-turn a,b`; no status label in two reads → `your-turn none`;
  in one read only, then 06 → keeps watching; a lagging read without a status label
  (`updated_at` older than the log label's build end) followed by one passing read without
  a status label → no `your-turn none` (only one read counted)
- quiet timer: a build starts in the poll where the 10-min timer would fire → the watch
  continues (no `stuck` / `your-turn` from that poll)
- build ends on 07, `blocked` added during it → `your-turn status-07:code-review (blocked)`;
  build ends on 07 after the issue was closed → `done closed`
- failed read (raise `GitHubReadError`) → warning printed once, `idle` after `--idle`;
  a later good read → GitHub path again
- `GitHubReadError` on every read never yields `jenkins-error`
- running build at start: no read before it finishes; `unstable` → `problem` (no read needed)
- `watch_only`: first read after 5 min
- no builds for the issue (empty listing), GitHub shows `status-07:code-review` →
  `your-turn status-07:code-review` from the read at start, before any sleep (no wait for
  `next_read`)

`tests/tools/test_jenkins_watch.py` (main wiring, `github_setup` faked as
`monkeypatch.setattr(jenkins_watch, "github_setup", ...)`, like `make_client` and `watch`:
the watcher binds the name at import, so patching the `jenkins_watch_labels` attribute has
no effect; no test reads the real user config or token):
- note printed and `watch` gets `github=None` (unconfigured repo, no token, `--issue`
  without `--repo`)
- `--inspect 7 --issue 43 --repo unknown` unaffected (no `github_setup` call)
- update the existing `watch` fakes so they accept the new `github=` keyword:
  `lambda *_: result` and `lambda *_: "jenkins-error"` → `lambda *_, **__: ...`;
  `fake_watch(_, options)` → `fake_watch(_, options, **__)`

## DATA

`watch()` returns the bare result name; the `RESULT:` line carries the detail.
