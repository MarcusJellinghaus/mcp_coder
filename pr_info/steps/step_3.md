# Step 3: Connect the PR check to list mode

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Step 2's `tools/jenkins_watch_prs.py` exists. Add the watch-level tests to
> `tests/tools/test_jenkins_watch_prs.py` and the `_repo` test first, then the
> connection. Run pylint, mypy, pytest (fast unit tests, `-n auto`) and
> `check_file_size(max_lines=750)`. Format with `run_format_code`, then make exactly
> one commit. If `tools/jenkins_watch.py` ends above 750 lines and can't be brought
> back without removing behaviour, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/jenkins_watch_issues.py` — `Entry`, `Repo`, `_repo()`
- `tools/jenkins_watch.py` — `read_repo`, `check_labels`, import, module docstring
- `tests/tools/test_jenkins_watch_prs.py` — watch-level tests appended
- `tests/tools/test_jenkins_watch_issues.py` — `_repo` sets `prs`
- `docs/repository-setup/internal.md` — the `tools/jenkins_watch.py` row

## WHAT / HOW

`tools/jenkins_watch_issues.py`:
- Import `PrState` and `check_prs` from `jenkins_watch_prs` (sibling-import style, with
  the `type: ignore` / `pylint: disable` comments) and `Labels` from
  `jenkins_watch_labels`.
- `Entry`: add `pr: PrState = field(default_factory=PrState)` (import `field`).
- `Repo`: add the last field
  `prs: Callable[[list[Entry], dict[int, IssueRead | None], Labels, float], list[str]] | None = None`
  with the comment `# list mode's PR check; None for --issue`. Positional construction
  (`single_repo`, tests) is unchanged.
- `_repo()`: pass `prs=functools.partial(check_prs, url)`.
- Module docstring: one sentence saying list mode also checks the PR of `status-10`
  entries (`jenkins_watch_prs`).

`tools/jenkins_watch.py`:
- Import `pr_decision` in a new sibling-import block, after the `jenkins_watch_labels`
  import:
  ```python
  from jenkins_watch_prs import (  # type: ignore[import-not-found]  # pylint: disable=import-error
      pr_decision,
  )
  ```
  `jenkins_watch_issues` does not re-export `pr_decision`, so don't add it to that
  import.
- `read_repo`, inside the existing `try`, right after `reads = repo.read()`:
  ```python
  fresh = [e for e in repo.entries if e not in skip and not e.missing]
  notes = repo.prs(fresh, reads, labels, now()) if repo.prs else []
  ```
  After the `if not repo.ok: say(... works again)` / `repo.ok = True` lines:
  `for note in notes: say(note)`.
  `GitHubReadError` from `repo.prs` takes the existing `GitHub check failed` path.
  `labels` is the closure variable `watch()` already loads before `read_repo`.
- `check_labels`: replace `decide(labels, status, closed, ignored)` with
  `pr_decision(labels, status, decide(labels, status, closed, ignored), entry.pr)`.
- Module docstring, edited in place with as few added lines as possible:
  - list-mode paragraph: after "status-10 (PR created) never times out", add that it
    ends at its PR: merged -> `done merged #<pr> into <base>`; closed, not found or
    ambiguous -> your-turn, and that a failed PR read prints
    `<entry> PR check failed` / `works again`;
  - `RESULT:` table, `done` row: `a merged label, "closed", or a merged PR (--issues)`.

`docs/repository-setup/internal.md` (the `tools/jenkins_watch.py` row): add that
`--issues` checks a `status-10` entry's PR (merged → `done … merged #<pr> into <base>`;
closed / not found / ambiguous → your-turn), helper module `tools/jenkins_watch_prs.py`.

## ALGORITHM

```
read_repo(repo, skip):
    reads = repo.read()                                    # may raise GitHubReadError
    notes = repo.prs(fresh entries, reads, labels, now()) if repo.prs else []   # may raise GitHubReadError
    ... existing ok handling ...; say each note; existing per-entry loop unchanged
check_labels(entry): ...; return finish(pr_decision(labels, status, decide(...), entry.pr), ...)
```

## DATA

`Repo.prs` returns lines; verdicts live in `entry.pr.verdict` (step 2).

## Tests

Watch-level tests, appended to `tests/tools/test_jenkins_watch_prs.py`. If that file
would pass about 600 lines, put them in `tests/tools/test_jenkins_watch_prs_watch.py`
instead.
- Reuse `run`, `FakeReads`, `issue`, `a`, `pair`, `logs`, `result_line`, `A_NAME`
  from `tests.tools.test_jenkins_watch_list` and `FakeClock`, `client_listing` from
  `tests.tools.test_jenkins_watch`.
- Build `Repo(name, reads, None, entries, prs=fake)`. `fake` is a typed callable that
  records the entries it got and sets `entry.pr.verdict`, or raises.

Cases:
1. Entry A at `status-10:pr-created`, fake sets
   `("done", "merged #7 into main")` → result `done`, and the last line starts with
   `RESULT: done 1490 merged #7 into main`.
2. Fake sets `("your-turn", "status-10:pr-created (no open PR)")` → line
   `RESULT: your-turn 1490 status-10:pr-created (no open PR)`; no `next:` line.
3. Fake returns `["1490 PR check failed: boom"]` → that text is printed; the watch
   goes on (ends `idle`, or as the test sets it up).
4. Fake raises `GitHubReadError("rate limit")` → output has
   `owner/repo GitHub check failed: rate limit`.
5. Entry with a running build → not in the entries the fake receives while it runs.
6. A stored verdict while the read shows the issue closed → `RESULT: done 1490 closed`.

`tests/tools/test_jenkins_watch_issues.py`: one test that a `Repo` built by
`setup_issues` (as the existing tests build it) has a callable `prs`, and that
`single_repo(...)` has `prs is None`.

Existing `--issue` tests pass unchanged.
