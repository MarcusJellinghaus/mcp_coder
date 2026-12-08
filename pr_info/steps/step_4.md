# Step 4 — `Options.repo`: `--repo` reaches the watch

## LLM prompt

Read `pr_info/steps/summary.md` (design change 6) and this file. Implement step 4 only: add
`Options.repo`, pass `args.repo` from `watch_cli`, and build the `--issue` entry with
`prefix=options.repo` in `watch()`. Tests first. No other behaviour change. Run format, pylint, mypy,
pytest (fast unit set); commit once.

## WHERE

- `src/mcp_coder/jenkins_tools/watch_output.py` — `Options`
- `src/mcp_coder/jenkins_tools/watch_cli.py` — `Options(...)` construction
- `src/mcp_coder/jenkins_tools/watch.py` — the `--issue` entry in `watch()`
- `tests/jenkins_tools/test_watch_cli.py`, `tests/jenkins_tools/test_watch_output.py` (if it builds
  `Options`)

## WHAT

```python
@dataclass(frozen=True)
class Options:
    ...
    since: float | clock_time | None = None
    # --repo: the [coordinator.repos.*] section; the --issue entry's display-name prefix.
    repo: str | None = None
```

`watch_cli.main`: `Options(..., since=args.since, repo=args.repo)`.

`watch()`:
```python
entries = (
    [Entry("", options.issue, prefix=options.repo)] if options.issue is not None else []
)
```

## HOW

- Safe for `--issue`: `owner_of` returns the single entry regardless of prefix; `--since` (the only
  other prefix user, via `look_back`) is rejected with `--issue`; `unwatched` / `missing` are list-mode
  only.
- In list mode `--repo` keeps its current meaning (bare `N` entries); `Options.repo` is passed but the
  list entries' prefixes still come from `setup_issues`.

## Tests (write first)

`test_watch_cli.py`: following the existing `fake_watch(_, options, **__)` pattern, assert
`options.repo == "mcp_coder"` for `--issue 43 --repo mcp_coder` and `None` without `--repo`
(fake `github_setup` and `make_client` as the neighbouring tests do).

## DATA

`Options.repo: str | None`; `Entry.prefix` of the `--issue` entry = `options.repo`.
