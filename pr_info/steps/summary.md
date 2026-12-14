# Summary — #1838 `mcp-coder issue-timeline`: the issue timeline as text or JSON

## Goal

A new CLI command prints one issue's timeline (built by #1833's
`services/issue_timeline` module) without the hub window, as text (default) or
as JSON (`--json`), for humans in a terminal and for LLM sessions.

```
mcp-coder issue-timeline <issue> [--repo <name>] [--json]
```

## Behaviour

- **Output:** text = `render.timeline_text` (unchanged; it already prints the
  part notes). `--json` = the serialised `IssueTimeline`, compact `json.dumps`.
- **Repo:** `--repo` takes a `[coordinator.repos.*]` section name (exact,
  case-sensitive) or `owner/repo` (case-insensitive). Without `--repo`: the
  origin remote of the current directory (`get_repository_identifier(Path.cwd())`),
  matched by `owner/repo` against the sections. No section for the cwd remote →
  GitHub part only; the Jenkins part reports `no executor_job_path for <owner/repo>`.
- **`repo_name` passed to `load_timeline`:** the section name when a section
  matches (builds are matched by it), else `owner/repo`.
- **Exit codes:**
  - 0 — the issue exists and at least one part loaded.
  - 1 — every part failed, or the issue does not exist (GitHub 404 / 410).
    The output is still printed.
  - 2 — unknown `--repo`, no git repo / origin remote in the current
    directory, argparse errors.
- Logging goes to stderr; stdout carries only the timeline.

## Architectural / design changes

1. **One repo resolver in `utils/repo_config.py`.** New frozen dataclass
   `RepoSection(name, repo_url, executor_job_path)`,
   `RepoSectionNotFoundError(ValueError)` and
   `resolve_repo_section(value) -> RepoSection`, which raises
   `RepoSectionNotFoundError` when no section matches. `resolve_repo_url`
   becomes a one-line wrapper (`.repo_url`); its behaviour and error message
   ("No coordinator section matches --repo …", matched by `/epic_run`) stay.
   The CLI resolves the cwd remote by calling the same function with
   `owner/repo` and treating only `RepoSectionNotFoundError` as "no section";
   config-load errors exit 2. The resolver lives
   in `utils` because `services` must not import `jenkins_tools`.
2. **Model additions in `services/issue_timeline/timeline.py`** (`IssueTimeline`):
   - `github_not_found: bool = False` — last field with a default (tests build
     the dataclass positionally).
   - `part_errors() -> dict[str, str | None]` — every part with its failure
     reason, `None` when it loaded. Parts are listed by hand; a part added
     later (#1835 `comments_error`, #1836 `pr_error`) adds its entry here and
     the CLI needs no change ("all parts failed" = `all(values)`). Ignored by
     the JSON serialiser (methods are not fields).
3. **404 / 410 detection in `load.py`.** `_github_part` returns a third value,
   `not_found`, set for a `GithubException` with status 404 or 410;
   `load_timeline` passes it into `IssueTimeline`.
4. **JSON serialiser next to the text renderer (`render.py`).**
   `timeline_json(timeline) -> str` over a small recursive converter:
   dataclass → `{"kind": type name, **fields}` (every dataclass, including
   `IssueTimeline` and `BuildInfo`); `datetime` → aware UTC ISO 8601
   (`+00:00`); `timedelta` → total seconds; tuple / list → list. Row types
   added later flow through without change, as long as no field is named
   `kind`: that name is reserved for the type and `_to_json` raises
   `ValueError` for such a field (#1836's PR row must use e.g. `action`; if it
   landed first, step 3 renames it). Untrusted comment bodies: if
   #1835 has landed when step 3 is implemented (comment row type and
   withholding helper exist), `_to_json` applies the helper, with a test that
   an untrusted body is absent from the JSON; otherwise #1835 applies it here
   when it lands after this issue.
5. **CLI command** `cli/commands/issue_timeline.py`: resolve the repo, call
   `load.load_timeline` (through the module, so tests can patch it), print,
   derive the exit code. Registered as a top-level command in TOOLS.

Not changed: the text renderer, `render.notes()`, the hub, `watch_issues._section`.

## Files

Created:

- `src/mcp_coder/cli/commands/issue_timeline.py`
- `tests/cli/commands/test_issue_timeline.py`

Modified:

- `src/mcp_coder/utils/repo_config.py` — `RepoSection`, `resolve_repo_section`, wrapper
- `src/mcp_coder/services/issue_timeline/timeline.py` — `github_not_found`, `part_errors()`
- `src/mcp_coder/services/issue_timeline/load.py` — 404 / 410 detection
- `src/mcp_coder/services/issue_timeline/render.py` — `timeline_json`
- `src/mcp_coder/cli/parsers.py` — `add_issue_timeline_parser`
- `src/mcp_coder/cli/main.py` — parser registration and lazy-import route
- `src/mcp_coder/cli/command_catalog.py` — description, TOOLS entry
- `tests/utils/test_repo_config.py`
- `tests/services/issue_timeline/test_timeline.py`
- `tests/services/issue_timeline/test_load.py`
- `tests/services/issue_timeline/test_render.py`
- `tests/cli/commands/test_help.py` — command count, TOOLS list
- `tests/cli/test_main.py` — `_command_name` parametrize
- `docs/cli-reference.md` — table row and `### issue-timeline` section
- `docs/repository-setup/claude-permissions/tool-inventory.md` — entry, count 6 → 7
- `docs/hub/architecture.md`, `tach.toml` — "later CLI" wording only

`tests/cli/test_help_anti_drift.py` and `tests/docs/test_cli_reference.py` need
no edit; they check the new command automatically.

## Steps

1. Repo resolver (`utils/repo_config.py`).
2. `IssueTimeline.github_not_found`, `part_errors()`, 404 / 410 detection.
3. JSON serialiser `timeline_json`.
4. CLI command, registration, CLI reference doc.
5. Permission inventory and stale wording docs.

## After merge (human)

Add `Bash(mcp-coder issue-timeline:*)` to `.claude/settings.local.json`
(protected file) and commit it.
