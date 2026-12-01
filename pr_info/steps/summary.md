# Summary: jenkins_watch `--issues` — watch a list of issues (#1528)

## Goal

`tools/jenkins_watch.py` gains `--issues`: one or more issues, comma-separated,
always list mode (also with one entry). Entries are `N` (this repo) or
`owner/repo#N`. Every listed issue gets the GitHub check; every `RESULT:` line
names the entry (or entries) it is about, exactly as passed. `--issue N` and
all-builds mode keep their behaviour and output byte for byte.

Needed by #1518 (`/epic_run`), which restarts the watcher with the issues still
in bot steps and `--since <listed>`.

## Architectural / design changes

### One loop, two kinds of state

`watch()` keeps a single polling loop. Its scalar issue state moves into two
small dataclasses (new helper module `tools/jenkins_watch_issues.py`):

- `Entry` — per listed issue: name as passed, issue number, display-name
  prefix (coordinator section name, or `None`), log label and end, last GitHub
  read, "missing from the issue cache" flag, empty-read count, shown labels,
  own `last_active` (stuck timer).
- `Repo` — per GitHub repo: name (`owner/repo`), `read()` callable returning
  `{issue: IssueRead | None}`, `waiting(client)` callable (or `None`), its
  entries, `ok` (last read worked), `next_read`.
- `WatchList(entries, repos)` — what list mode passes to `watch()`.

Modes map onto this without a second loop:

| Mode | Entries | Repos | Build owner |
|---|---|---|---|
| all builds | none | none | `None` (today's all-builds branch) |
| `--issue N` | one, `name=""` | one wrapping `GitHubCheck` (`{N: github.read()}`, `github.waiting_build`), or none without a check | the one entry owns every listed build |
| `--issues` | one per entry | one per repo | `entry_of(build)` via `GROUP_NAME` (prefix, issue) |

`--issue N` entries and repos have the name `""`, so every prefix and every
`RESULT:` name is empty there → single-mode output is unchanged without a mode
switch in the output code. A list-mode flag (`issues is not None`) is needed
only for: 2-min reads (single keeps 5), `status-10` never timing out, the
missing-from-cache note, look-back entry names, and skipping the Jenkins
listing when no entry has a section.

### Timers

One `touch(entry)` resets both the entry's `last_active` and the global one
(today these were one variable, so single mode can't drift). `stuck` uses the
entry's timer; `idle` and `heartbeat` use the global timer. `idle` fires only
when no entry of a working repo has a shown label.

### GitHub reads

- `read_issues(repo_id, repo_url, issues, utcnow)` in
  `tools/jenkins_watch_labels.py`: one `get_all_cached_issues(...,
  additional_issues=issues)` per repo; `None` for an issue not in the cache.
  `GitHubCheck.read()` becomes a thin wrapper (same errors, same call).
- A repo read is applied to an entry only if that entry has no running build
  or finished a build in this poll ("their problem must win", per issue).

### Look-back

`look_back(..., names=None)`: an optional `(prefix, issue) → entry name` map;
with it, finding lines read `unresolved <entry>: …`. Return value and default
format unchanged. The caller takes the entry names from the last `found` lines
(`found_names`).

### Repo mapping

Own loop over `[coordinator.repos.*]` comparing `RepoIdentifier.full_name`
case-insensitively (https and ssh). Not `find_repo_section_by_url` /
`get_repo_flag` (exact match). Bare `N` → `--repo`'s section `repo_url`, else
`get_repository_identifier(cwd)`. No section → `note:` line, labels only.

### Result format (list mode)

`RESULT: <name> <entries>[ <detail>]; listed HH:MM:SS` — entries
comma-separated, as passed. `; listed` only when a Jenkins listing ran.
Global results (`heartbeat`, `idle`, `jenkins-error`) name no entry.

## Files

### Created

- `tools/jenkins_watch_issues.py` — `Entry`, `Repo`, `WatchList`,
  `LIST_READ_MINUTES`, `setup_issues`, `combined_pattern`, `entry_of`,
  `found_names`.
- `tests/tools/test_jenkins_watch_issues.py` — tests of the helper module (step 3).
- `tests/tools/test_jenkins_watch_list.py` — list-mode `watch()` and
  `main()` tests (steps 5–6).

### Modified

- `tools/jenkins_watch_labels.py` — `read_issues`; `GitHubCheck.read` wraps it.
- `tools/jenkins_watch_since.py` — `look_back(..., names=None)`.
- `tools/jenkins_watch.py` — `watch()` on `Entry` / `Repo` state, `issues=`
  keyword, `--issues` in `main()`, module docstring.
- `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat` — usage lines.
- `docs/repository-setup/internal.md` — watcher row.
- `vulture_whitelist.py` — only if new tests register fixtures via
  `@pytest.fixture(name=...)`.

### Extended (new tests appended; existing tests unchanged)

- `tests/tools/test_jenkins_watch_labels_github.py` — `read_issues` (step 1).
- `tests/tools/test_jenkins_watch_since.py` — `look_back(names=…)` (step 2).

### Unchanged (must stay green without edits)

`tests/tools/test_jenkins_watch.py`, `test_jenkins_watch_github.py`,
`test_jenkins_watch_labels.py`, `test_jenkins_watch_follow.py`;
`tools/jenkins_watch_follow.py`; the `/jenkins_watch` skill.

## Constraints carried into every step

- Helpers never import `jenkins_watch` (circular import).
- Names tests monkeypatch on `jenkins_watch` stay: `watch`, `github_setup`,
  `make_client`, `configured_executor_job` (and, new, `setup_issues`).
- `--issue` call stays exactly `watch(client, options, github=github)`.
- `tools/jenkins_watch.py` must stay ≤ 750 lines (CI hard limit); new list
  code belongs in `tools/jenkins_watch_issues.py`.
- Checks after each step: `run_format_code`, pylint, mypy, pytest
  (`-n auto`, unit markers excluded).

## Steps

1. `read_issues` in `jenkins_watch_labels.py`.
2. `look_back(names=…)` in `jenkins_watch_since.py`.
3. Helper module `jenkins_watch_issues.py` (entries, repos, pattern, mapping).
4. Refactor `watch()` onto `Entry` / `Repo` state — no behaviour change.
5. List mode in `watch()` (`issues=` keyword).
6. `--issues` in `main()`.
7. Docs: module docstring, `.sh` / `.bat` usage, `internal.md`.
