# Step 9 — All-builds mode and `--since`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_9.md`. Implement only this step, test first: write the scenario tests of the contract section "All builds and --since (all)" of `docs/hub/watch-contract.md`, then extend the watch package. Port the look-back rules of `src/mcp_coder/jenkins_tools/watch_since.py` (`look_back`) without any log read (WX-19). One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/since.py` (new)
- `src/mcp_coder/hub/core/watch/step.py`, `builds.py` (extend for mode all)
- `tests/hub/core/watch/test_scenarios_all.py` (new)

## WHAT

```python
# watch/since.py
@dataclass(frozen=True)
class Finding:
    key: IssueKey
    build: BuildInfo

def window_start(since: float | time, now: datetime) -> datetime
    """Minutes back, or the latest past local clock time."""

def look_back(builds: Sequence[BuildInfo], since: float | time, now: datetime,
              registry_key: Callable[[BuildInfo], IssueKey | None],
              watched: Callable[[IssueKey], bool]) -> tuple[list[str], list[Finding]]
    """Info lines (truncation, unnamed note, or the 'no unresolved failures' summary) and findings."""

# watch/step.py — mode switch inside Watch, introduced here
def _listed(self) -> bool           # mode all (step 10 adds issues, step 11 epic): "; listed HH:MM:SS"
```

## HOW

- Input: `BUILD_LIST.builds` of the first good snapshot; `registry_key` maps a build to its issue (`build_issue` of `sources/jenkins.py`, with the engine's registry spelling); builds that map to no issue are ignored (WC-94).
- Mode all: rows of `options.repos` only (not `scope.keys()`); the watch ends on `problem`, `stalled`, a log label with `failure: true` (`your-turn <label>; #<n> <display name>`, `next:` before it), `unresolved`, `idle` (`idle; newest <build line>`), `heartbeat`, `jenkins-error`; every `RESULT:` ends with `; listed HH:MM:SS` via `_listed()` (true in mode all; `listed(last_listed)` of `lines.py` with the `fetched_at` of the last good `BUILD_LIST`). A finished build's log label without `failure: true` → `label <label>: #<n> <display name>` and the watch goes on (WC-41).
- Mode all, GitHub labels (WC-95, WX-19): the watch checks the cached labels in `snapshot.issues` of the issues the `--since` look-back checked and of the issues with a running or newly finished executor build in `options.repos`. A single status label whose `StatusInfo.failure` is true ends the watch with `next:` (when it has commands), then `RESULT: your-turn <label>; #<n> <display name>; listed HH:MM:SS`, naming the issue's newest build from `BUILD_LIST`. No log is read for it.
- `--watch-only` in mode all follows step 6's `--watch-only` rule: no start check, so for WC-05 there is no `newest` line and the `failure` #7 that ended before start gives no `problem`. The watch ends with `RESULT: idle; newest failure  #7  …; listed HH:MM:SS` (the `idle` detail still names the newest build).
- `--since` replaces the start check (also with `--watch-only`); the finding lines `unresolved <name>: <job path> #<n> <status>` come last, right before the result; `<name>` = entry name, else `<section> #<issue>`. `--idle`/`--report` count from the end of the look-back (WC-45).
- `--since` in modes `issues` / `epic` uses the same function with `watched` = entries / open candidates (used by steps 10 and 11).

## ALGORITHM (`look_back`)

```
start = window_start(since, now); keep builds that map to a watched issue, are not not_built/unknown, and ended at/after start or still run
lines += truncation line when a job path lists RECENT_LIMIT finished builds and the oldest started inside the window or < 3 h before it
per issue: newest kept build decides: running → skip; status in PROBLEM_STATUSES → Finding
lines += "note: <n> unnamed running build(s), …" when unnamed running builds exist
no findings → lines += "no unresolved failures since HH:MM:SS (<groups> issues checked)"
return lines, findings (findings ordered newest issue first)
```

## DATA

- End of a build: `build_end(build)` (start + duration), so a build that started before the window and ended inside it counts (WC-93).

## Tests (write first)

`test_scenarios_all.py`: WC-04 and WC-05 (moved from step 6: they need the `options.repos` filter, the `idle; newest <build line>` detail and `; listed`), WC-40 … WC-48 and WC-92 … WC-95, each asserting the normalised lines and the exit code of its contract row; WC-40 also asserts the saved file equals the cache file and no other file is saved. Unit tests of `window_start` (clock time later than now → yesterday) and of the truncation rule.
