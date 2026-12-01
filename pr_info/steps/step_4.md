# Step 4: refactor `watch()` onto `Entry` / `Repo` state — no behaviour change

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`) only. This is a pure refactor: no new tests, no
test edits. Every existing test in `tests/tools/test_jenkins_watch*.py` must
pass unchanged. Run `run_format_code`, pylint, mypy and pytest (`-n auto`,
unit markers excluded). One commit.

Precondition: if an existing test can only pass by editing it, write one line
to `pr_info/.blocked.txt` naming the test and stop.

## WHERE

- `tools/jenkins_watch.py` — `watch()` only (signature unchanged in this step).
- Imports `Entry`, `Repo` from `jenkins_watch_issues`.

## WHAT

Replace `watch()`'s scalar issue state (`log_label`, `log_end`, `github_ok`,
`last_read`, `empty_reads`, `shown`, `next_read`, the stuck use of
`last_active`) with `entries: list[Entry]` and `repos: list[Repo]`:

```python
# Built at the top of watch() from options.issue / github:
entries = [Entry("", options.issue)] if options.issue is not None else []
repos = [Repo("", lambda: {options.issue: github.read()}, github.waiting_build, entries)] \
        if github is not None and entries else []
```

Closures inside `watch()` (all names/prefixes are `""` here, so output is unchanged):

```python
def tag(name: str) -> str: return f"{name} " if name else ""
def named(hit: Iterable[Entry]) -> str          # " 1490,owner/repo#12" or ""
def result(name: str, detail: str = "", hit: Iterable[Entry] = ()) -> str
def touch(entry: Entry) -> None                 # entry.last_active = global last_active = now()
def owners(builds) -> dict[Entry | None, list[BuildInfo]]
def read_repo(repo: Repo, skip: set[Entry]) -> None
def check_labels(entry: Entry) -> str | None
def on_finished(owner: Entry | None, pairs) -> str | None
```

## HOW

- `owners`: no entries → `{None: builds}` (today's all-builds path); one entry
  → `{entry: builds}` (it owns every listed build — its pattern may be
  unanchored). Step 5 adds the list-mode mapping. Keep newest-first order.
- `result`: `RESULT: <name><named(hit)><detail>`, then the existing
  `; listed` suffix rule (`options.issue is None and listed is not None`).
- `read_repo`: today's `read_github` per repo: sets `repo.next_read`, calls
  `repo.read()`; `GitHubReadError` → `say(f"{tag(repo.name)}GitHub check failed: …")`
  once, `repo.ok = False`; recovery → `"{tag}GitHub check works again"`. For each
  entry of the repo not in `skip`: store `last_read`, update `empty_reads` via
  `current_status(entry.log_label, entry.log_end, read)`. A `None` read is
  handled in step 5 (cannot occur here).
- `check_labels(entry)`: today's body on the entry's fields; label change →
  `touch(entry)`, `say(f"{tag(entry.name)}label: …")`, `PR created` likewise;
  `next:` line likewise (inside `finish`, which gets the entry).
- `on_finished(owner, pairs)`: `owner` is an `Entry` → record newest labelled
  log on it; `None` → today's all-builds failure-label branch (unchanged text).
- Start check: for each `(owner, own)` in `owners(previous)` with `own` and not
  `running(own)` (skipped with `--watch-only` / `--since`): inspect newest;
  problem status → collect owner; else `on_finished`. Collected problems →
  `result("problem", hit=…)`.
- After the start check or look-back, every repo gets
  `repo.next_read = start + GITHUB_READ_MINUTES * 60` (today's
  `next_read = start + …`, jenkins_watch.py:371), so the first poll does not read
  GitHub at once under `--watch-only` or when builds run at start.
- Initial read (not with `--watch-only`): per repo, `read_repo(repo, skip={entries with running builds})`
  only if some entry of it has none running; then `check_labels` for every entry.
- Poll: problems among changed builds → `result("problem", hit=their owners)`,
  owners without repeats in first-seen order (`dict.fromkeys`), so two failing
  builds of one entry give `problem 1490`, not `problem 1490,1490` (the same
  for the start check's collected owners). Tested in step 5 (here names are `""`);
  `on_finished` per owner; per repo: `due = now() >= repo.next_read`, entries
  that finished a build this poll, entries running; with
  `retry = due and an entry of the repo is not running`, read when
  `(finished_entries or retry) and (repo.ok or retry)`,
  skipping running entries without a finished build; then `check_labels` for
  every entry that finished a build or (due and not running). Entries without
  a repo: `check_labels` when they finished a build.
- Stall: `result("stalled", hit=[owner of the stalled build] if it is an Entry)`.
- Running builds: `touch(owner)` per running owner (global timer always).
- Stuck: for each repo with `ok`, each entry with `shown`, not `entry.missing`
  (always `False` in this step; set in step 5), and
  `now() - entry.last_active >= COORDINATOR_IDLE_MINUTES*60`: `repo.waiting`
  and `repo.waiting(client)` → `touch(entry)`, `say(f"{tag}executor build waits for an agent; timer restarted")`;
  else `finish(timeout_result(...), entry)`.
- Idle: `not any(r.ok and e.shown and not e.missing for r in repos for e in r.entries)`
  and global timer (a missing entry is watched through its logs only, like an
  issue without a working GitHub check).
- `--since` and the start reset (`start = last_active = now()`) also reset each entry's `last_active`.
- Keep `GITHUB_READ_MINUTES` for every repo here.
- `jenkins_watch.py` must end ≤ 750 lines; if it grows past ~680, move pure
  helpers (e.g. `owners` as a function taking entries) into `jenkins_watch_issues.py`.

## ALGORITHM (poll, per repo)

```
fin = {owner for b in finished if isinstance(owner_of(b), Entry)}; run = {owners of running builds}
for repo in repos:
    due = now() >= repo.next_read; idle_entries = [e for e in repo.entries if e not in run]
    retry = due and idle_entries          # today's `due`: time is up and nothing of it runs
    if (fin & set(repo.entries) or retry) and (repo.ok or retry):
        read_repo(repo, skip=run - fin)
    for e in repo.entries: if e in fin or (due and e not in run): ended = check_labels(e) -> return if set
for e in entries without a repo: if e in fin: ended = check_labels(e) -> return if set
```

## DATA

No new return values; `watch()` still returns the result name.
