# Step 5: list mode in `watch()` — the `issues=` keyword

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_5.md`) only. Write the tests first, then the code. Run
`run_format_code`, pylint, mypy and pytest (`-n auto`, unit markers excluded);
all must pass, existing tests unchanged. One commit.

## WHERE

- `tools/jenkins_watch.py` — `watch()` gains one keyword argument.
- `tests/tools/test_jenkins_watch_list.py` — new file.

## WHAT

```python
def watch(client, options, sleep=time.sleep, now=time.monotonic, github=None,
          utcnow=lambda: datetime.now(UTC), issues: WatchList | None = None) -> str:
```

With `issues`: `entries, repos = issues` (instead of the step-4 single-issue
construction; `options.issue` is `None`, `github` unused). The `--issue` call
stays `watch(client, options, github=github)`.

## HOW (list mode only, i.e. `issues is not None`)

1. **Build ownership**: `owners()` maps each build with `entry_of(build, entries)`;
   builds mapping to no entry are ignored.
2. **No listing**: when `options.pattern is None` (no entry has a section),
   `list_builds` returns `([], None)` without calling Jenkins, so `listed`
   stays `None` → results carry no `; listed` suffix.
3. **Read interval**: `LIST_READ_MINUTES` (2) for `next_read`; single mode keeps `GITHUB_READ_MINUTES`.
4. **Missing from cache**: in `read_repo`, a `None` read for an entry →
   first time `say(f"note: {entry.name}: not in the issue cache; watching its build logs only")`,
   `entry.missing = True`; reads for a missing entry are ignored (its
   `last_read` stays `None`). Other entries of the repo are unaffected.
5. **`status-10` never times out**: in the stuck check, skip entries whose
   `shown` label has `bots_follow_up` in `labels.workflow`.
6. **`--since`**: pass `names={(e.prefix, str(e.issue)): e.name for e in entries if e.prefix}`
   to `look_back`; on `found`, `result("unresolved", f" {','.join(found_names(lines, found))}")`
   (single and all-builds keep `f" {found}"`).
7. Everything else comes from step 4 with non-empty names: `RESULT:` names
   (`your-turn`, `done`, `stuck`, `problem`, `stalled`), prefixed `label:` /
   `next:` / `PR created` / waiting-build lines, `owner/repo` prefix on
   GitHub-check failed / works-again lines, per-entry stuck timer, global
   idle / heartbeat, per-entry read skip while its own build runs.
8. Keep `jenkins_watch.py` ≤ 750 lines.

## ALGORITHM (list-mode switches)

```
entries, repos = issues if issues else single_issue_state(options, github)
read_minutes = LIST_READ_MINUTES if issues else GITHUB_READ_MINUTES
owners(): issues -> group by entry_of(b, entries) (skip None)
list_builds(): issues and options.pattern is None -> return [], None
stuck: if issues and labels.workflow.get(entry.shown[0], {}).get("bots_follow_up"): continue
since: names = {...} if issues else None; found -> names joined if issues else count
```

## DATA

Example result lines:
`RESULT: your-turn owner/repo#12 status-04:plan-review; listed 10:00:00`,
`RESULT: problem 1490,owner/repo#12; listed 10:00:00`,
`RESULT: done 1490 closed; listed 10:00:00`,
`RESULT: unresolved 1490,owner/repo#12; listed 10:00:00`,
`RESULT: idle` (no listing ran).

## Tests (`tests/tools/test_jenkins_watch_list.py`)

Reuse `FakeClock`, `build`, `client_listing`, `label_log`, `jenkins_watch`
from `tests.tools.test_jenkins_watch` (as `test_jenkins_watch_github.py` does).
Build `WatchList` directly with `Entry`/`Repo` and fake `read` / `waiting`
callables; builds named `"mcp_coder - #1490 - implement - #N"` /
`"other - #12 - …"`; `options.pattern = combined_pattern(entries)`.

- build of entry B ends on a human label → `RESULT: your-turn B <label>; listed …`; `B label: …` and `B next: …` lines.
- one poll with failures of two entries → `RESULT: problem A,B; listed …`.
- stalled build → result names its entry.
- closed issue read → `RESULT: done A closed`.
- read applies only to an entry without a running build: A runs, B's read says closed → `done B`; A's closed read while A runs → not applied.
- stuck uses the entry's own timer: A's running builds don't keep B from `stuck B …`.
- `status-10` shown: no `your-turn` after 10 quiet minutes; a later read with `status-99:merged` → `done`.
- idle only when no entry of a working repo shows a label.
- reads every 2 min (`read` call times).
- entry missing from the read (`None`) → one note line, other entry still decided by labels.
- read failure → `owner/repo GitHub check failed: …` once.
- no entry with a section (`pattern None`) → `client.get_recent_builds` never called; result has no `; listed`.
- `--since` with entries → `RESULT: unresolved A,B; listed …` and finding lines starting `unresolved A: `.
- start check per entry: A's newest build failed, B's succeeded → `problem A`.
