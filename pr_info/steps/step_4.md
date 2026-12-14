# Step 4 — `mcp-coder issue-timeline` command

## LLM prompt

> Read `pr_info/steps/summary.md` (Behaviour and design change 5), then
> implement `pr_info/steps/step_4.md`: the command module, its parser, the
> route in `main.py`, the catalog entry, the CLI reference section and the
> tests. Steps 1–3 are done (`resolve_repo_section`, `github_not_found`,
> `part_errors()`, `timeline_json`). Tests first, then code. One commit.

## WHERE

- `src/mcp_coder/cli/commands/issue_timeline.py` (new)
- `src/mcp_coder/cli/parsers.py` — `add_issue_timeline_parser`, after `add_config_parsers`
- `src/mcp_coder/cli/main.py` — import and call the parser function in
  `create_parser`; route with a lazy import
- `src/mcp_coder/cli/command_catalog.py`
- `docs/cli-reference.md`
- `tests/cli/commands/test_issue_timeline.py` (new)
- `tests/cli/commands/test_help.py`, `tests/cli/test_main.py`

## WHAT

`cli/commands/issue_timeline.py`:

```python
def _resolve_repo(repo: str | None) -> RepoSection:
    """Return --repo's section, else the cwd origin's section, else the bare cwd repo.

    Raises:
        ValueError: Unknown --repo, no GitHub origin remote in the current
            directory, or an unreadable / malformed config.toml.
    """

def execute_issue_timeline(args: argparse.Namespace) -> int:
    """Print the issue timeline as text or JSON.

    Returns:
        0 issue exists and a part loaded; 1 issue missing or every part failed
        (output still printed); 2 unknown --repo or no git repo / origin.
    """
```

`cli/parsers.py`:

```python
def add_issue_timeline_parser(subparsers: Any) -> None:
    """Add the issue-timeline command parser."""
```

- `subparsers.add_parser("issue-timeline", help=COMMAND_DESCRIPTIONS["issue-timeline"],
  formatter_class=WideHelpFormatter, epilog=...)`
- positional `issue` (`type=_positive_int`, help "GitHub issue or PR number"):
  a small module-level helper in `parsers.py`, in the style of the existing
  `--ci-timeout` / `--fix` validators there, that returns `int(value)` and
  raises `argparse.ArgumentTypeError` for a non-integer or a value `< 1`, so
  `0` and negative numbers exit 2 as usage errors
- `--repo` (`metavar="REPO"`, help: coordinator section name or owner/repo;
  default: the current directory's origin remote)
- `--json` (`store_true`, help: print the timeline model as JSON)
- epilog:

```
Exit codes:
  0  Timeline printed; the issue exists and at least one part loaded
  1  Timeline printed, but the issue does not exist or every part failed
  2  Error (unknown --repo, no git repo or origin remote in the current
     directory, usage error)
```

`command_catalog.py`: `"issue-timeline": "Print an issue's timeline as text or JSON"`
in `COMMAND_DESCRIPTIONS`; append `"issue-timeline"` last in the TOOLS list.

`main.py` route (same pattern as `merge-pr`):

```python
elif args.command == "issue-timeline":
    from .commands.issue_timeline import (  # noqa: PLC0415  # startup
        execute_issue_timeline,
    )
    return execute_issue_timeline(args)
```

## HOW

- Imports in the command module: `resolve_repo_section`, `RepoSection`,
  `RepoSectionNotFoundError` from `...utils.repo_config`; `get_repository_identifier` from
  `...mcp_workspace_git`; `from ...services.issue_timeline import load`;
  `timeline_json`, `timeline_text` from `...services.issue_timeline.render`.
- Call `load.load_timeline(...)` through the module (tests patch it).
- Unexpected exceptions are left to `main()`'s top-level handler (exit 2).

## ALGORITHM

```
_resolve_repo: if repo: return resolve_repo_section(repo)
  ident = get_repository_identifier(Path.cwd()); None -> ValueError("No GitHub origin remote in <cwd>: run from the repo root or pass --repo")
  try: return resolve_repo_section(ident.full_name)
  except RepoSectionNotFoundError:   # only no-match; config.toml errors (plain ValueError) propagate -> exit 2
      return RepoSection(ident.full_name, ident.https_url, None)
execute: try section = _resolve_repo(args.repo) except ValueError as e: logger.error("%s", e); return 2
  timeline = load.load_timeline(section.name, section.repo_url, section.executor_job_path, args.issue, None, datetime.now(UTC))
  print(timeline_json(timeline) if args.json else timeline_text(timeline))
  return 1 if timeline.github_not_found or all(timeline.part_errors().values()) else 0
```

## DATA

- stdout: the text or the JSON, nothing else. Errors go through `logger` (stderr).

## Docs — `docs/cli-reference.md`

- Tools table, after `config get`:
  ``| [`issue-timeline`](#issue-timeline) | Print an issue's timeline as text or JSON |``
  (must equal the catalog description).
- `### issue-timeline` section after `### config get` (before `## Common Patterns`):
  usage line, repo resolution (section name / `owner/repo`, default cwd origin
  remote; without a section the Jenkins part reports `no executor_job_path`),
  JSON shape (`kind` on every object, UTC ISO times, durations in seconds,
  `*_error`, `jenkins_note`, `github_not_found`), exit codes 0/1/2, an example.
- Only mention the flags `--repo` and `--json` in this section:
  `tests/docs/test_cli_reference.py` rejects flags the command does not have.

## Tests (write first)

`tests/cli/commands/test_issue_timeline.py` — patch
`issue_timeline.resolve_repo_section`, `issue_timeline.get_repository_identifier`
and `load.load_timeline` (a fake returning a scripted `IssueTimeline` and
recording its arguments); no GitHub / Jenkins calls:

- Parsing via `create_parser()`: `issue-timeline 1827` → `issue == 1827`,
  `repo is None`, `json is False`; `--repo x --json` set; missing issue,
  non-int issue, `0` and a negative number (`-- -5`, or `-5` as argparse
  accepts it) → `SystemExit` code 2 (parametrized).
- `--repo name`: `load_timeline` gets the section's name, URL, job, the issue
  number, `paused_until=None` and an aware `now`.
- cwd remote with a section: `resolve_repo_section` called with `owner/repo`;
  the section is used.
- cwd remote without a section (`resolve_repo_section` raises
  `RepoSectionNotFoundError("No coordinator section matches --repo '...' ...")`):
  `load_timeline` gets `(owner/repo, https_url, None)`.
- cwd remote with a broken config (`resolve_repo_section` raises a plain
  `ValueError`, e.g. the TOML parse error `load_config()` raises): exit 2,
  the config error is logged, `load_timeline` not called, stdout empty — no
  `no executor_job_path` output.
- No origin (`get_repository_identifier` → `None`): exit 2, error mentions
  "run from the repo root or pass --repo", `load_timeline` not called, stdout empty.
- Unknown `--repo` (`RepoSectionNotFoundError`): exit 2, stdout empty.
- Exit codes, parametrized over the returned timeline: both parts ok → 0;
  only GitHub failed → 0; only Jenkins failed (e.g. "Jenkins not configured: …")
  → 0; both failed → 1; `github_not_found=True` with Jenkins loaded → 1.
  Output is printed in every case.
- Text output equals `timeline_text(timeline)`; `--json` output parses with
  `json.loads` and has `kind == "IssueTimeline"`.
- `main()` with `sys.argv = ["mcp-coder", "issue-timeline", "5"]` routes to
  `execute_issue_timeline` (patched in its module).

`tests/cli/commands/test_help.py`: add `"issue-timeline"` to the expected
commands, count 29 → 30, append it last to the TOOLS list.

`tests/cli/test_main.py`: add
`(argparse.Namespace(command="issue-timeline"), "issue-timeline")` to the
`test_command_name` parametrize.
