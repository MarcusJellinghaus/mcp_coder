# Step 3: helper module `tools/jenkins_watch_issues.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_3.md`) only. Write the tests first, then the code. Run
`run_format_code`, pylint, mypy and pytest (`-n auto`, unit markers excluded);
all must pass. One commit.

## WHERE

- `tools/jenkins_watch_issues.py` — new module. Imports siblings the way
  `jenkins_watch_since.py` does (`# type: ignore[import-not-found]  # pylint: disable=import-error`).
  Never import `jenkins_watch`.
- `tests/tools/test_jenkins_watch_issues.py` — new file (tools dir is already on `sys.path` via `tests/tools/conftest.py`; import with `importlib.import_module("jenkins_watch_issues")`).

## WHAT

```python
LIST_READ_MINUTES = 2  # list mode's GitHub read interval (single mode keeps 5)

@dataclass(eq=False)  # identity hash: entries are dict keys in watch()
class Entry:
    name: str                  # as passed; "" for --issue (no prefixes, no names)
    issue: int
    prefix: str | None = None  # coordinator section name = display-name prefix
    log_label: str | None = None
    log_end: datetime | None = None
    last_read: IssueRead | None = None
    missing: bool = False      # not in the issue cache: later reads ignored
    empty_reads: int = 0
    shown: list[str] | None = None
    last_active: float = 0.0   # stuck timer

@dataclass(eq=False)
class Repo:
    name: str                                          # "owner/repo"; "" for --issue
    read: Callable[[], dict[int, IssueRead | None]]
    waiting: Callable[[JenkinsClient], bool] | None    # None: no executor job known
    entries: list[Entry]
    ok: bool = True
    next_read: float = 0.0

class WatchList(NamedTuple):
    entries: list[Entry]
    repos: list[Repo]

def setup_issues(text: str, repo: str | None, job: str | None, cwd: Path
                 ) -> tuple[WatchList, list[str]]: ...
def combined_pattern(entries: list[Entry]) -> re.Pattern[str] | None: ...
def entry_of(build: BuildInfo, entries: list[Entry]) -> Entry | None: ...
def found_names(lines: list[str], found: int) -> list[str]: ...
```

## HOW

- `setup_issues` — `text` is `--issues`; `repo` is `--repo` (a section name);
  `job` is `--job` or `configured_executor_job()` (computed by `main()`, because
  tests monkeypatch `configured_executor_job` on `jenkins_watch`); `cwd` is the
  workspace. Raises `ValueError` with a user-facing message (`main()` turns it
  into `parser.error`, exit 2). Returns the watch list and the `note:` lines to print.
- Sections: own loop over `load_config()["coordinator"]["repos"]`; key
  `RepoIdentifier.from_repo_url(repo_url).full_name.lower()`; skip non-dict
  sections and missing / unparseable `repo_url`; first section wins.
  Do not use `find_repo_section_by_url` / `get_repo_flag`.
- Bare `N`, resolved only when a bare entry exists: with `repo` → that section's
  `repo_url` (no section or no `repo_url` → `ValueError`), and the display-name
  prefix of every bare entry is `repo` itself — not looked up again by URL, so
  another section with the same `repo_url` can't supply it; else
  `get_repository_identifier(cwd)` (`None` → `ValueError`), prefix from the
  URL lookup.
- `owner/repo#N` without a section → `RepoIdentifier.from_full_name(...)`; with
  a section → the identifier parsed from its `repo_url` (keeps its hostname).
- Duplicates: key `(full_name.lower(), issue)`; first spelling kept.
- Notes: an entry without section →
  `note: <name>: no [coordinator.repos.*] section for <owner/repo>; watching its GitHub labels only`.
  No GitHub token (`get_github_token()` falsy) →
  `note: no GitHub token: no GitHub check, watching the logs only` and no repos;
  else call `set_traffic_log_context("jenkins_watch")` once.
- Per repo: `read = functools.partial(read_issues, repo_id, url, issues)` with
  `url` = the section's `repo_url`, else `repo_id.https_url`;
  executor job = section's `executor_job_path`, else `job`, else none;
  `waiting = partial(_waiting, executor_job)` with
  `_waiting(job, client) -> bool: find_waiting_build(client, job) is not None`, or `None`.
  Repo name = `full_name` as written in the first entry/section for that repo.
- `combined_pattern`: `^(?:<esc p1> - #<n1>|<esc p2> - #<n2>) - ` over entries
  with a prefix; `None` when none has one (→ no Jenkins listing in list mode).
- `entry_of`: `GROUP_NAME` (from `jenkins_watch_since`) match → the entry with
  equal `prefix` and `issue`; else `None`.
- `found_names`: `[line.split(":", 1)[0].removeprefix("unresolved ") for line in lines[len(lines) - found:]]` (0 → `[]`).
- Module docstring: purpose (list mode of `--issues`), entry forms, no import of `jenkins_watch`.

## ALGORITHM (`setup_issues`)

```
items = [s.strip() for s in text.split(",") if s.strip()]; none -> ValueError
sections = _sections(); default = None
for item: m = ENTRY.fullmatch(item) else ValueError; repo_id = from_full_name(m.repo) or (default ??= _default_repo(repo, cwd))
    key = (repo_id.full_name.lower(), int(m.issue)); skip if seen
    prefix = repo if (bare and repo) else name of sections.get(key[0]) or None
    entries.append(Entry(item, issue, prefix=prefix)); note if prefix is None
group entries by key[0] -> Repo(name, read partial, waiting partial, entries)  (skipped without a token)
return WatchList(entries, repos), notes
```

`ENTRY = re.compile(r"(?:(?P<repo>[^/#\s]+/[^/#\s]+)#)?(?P<issue>\d+)")`.

## DATA

`setup_issues("1490,owner/Other#12,1490", None, "A/Executor", cwd)` with
sections `mcp_coder → https://github.com/me/mcp_coder` and
`other → git@github.com:owner/other.git` →
entries `[Entry("1490", 1490, "mcp_coder"), Entry("owner/Other#12", 12, "other")]`,
two repos, no notes.

## Tests (monkeypatch `load_config`, `get_repository_identifier`, `get_github_token`, `set_traffic_log_context`, `read_issues`/`find_waiting_build` on the helper module)

- bare and `owner/repo#N` entries map to sections case-insensitively, https and ssh URLs.
- duplicates (`1490,1490`; `1490` and `me/MCP_CODER#1490`) count once, first spelling.
- entry without section → `prefix None` + one note; still in a repo (labels only).
- `--repo` names the section for bare entries; `--repo` unknown / without `repo_url` → `ValueError`; no origin remote → `ValueError`; bad entry text → `ValueError`.
- `--repo` unknown but only `owner/repo#N` entries → no error.
- two sections `a` and `b` with the same `repo_url`: `--repo b` with bare `1490` → `prefix == "b"` (not `a`, the first by URL).
- no token → note, `repos == []`.
- one repo for a bare `N` and `owner/repo#N` of the same repo; its `read` passes both issues.
- executor job: section's, else `job`, else `waiting is None`.
- `combined_pattern`: anchored alternation, regex-escaped prefix; `None` without sections; does not match `other - #14901 - …`.
- `entry_of`: maps by (prefix, issue); unnamed build `#5` → `None`.
- `found_names`: last `found` lines; `found == 0` → `[]`.
