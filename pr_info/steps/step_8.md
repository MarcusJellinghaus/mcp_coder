# Step 8 — CLI command `mcp-coder watch`, registration, docs, contract fixes

## LLM prompt

> Read `pr_info/steps/summary.md` (section "Thin CLI command") and this file, `pr_info/steps/step_8.md`. Implement only this step, test first. Follow `src/mcp_coder/cli/commands/hub.py` and `cli/registry.py` for the registration pattern; keep every `hub` import function-local. The contract rows WC-06 … WC-10, WC-16, WC-17, WC-39, WC-63, WC-69, WC-70 of `docs/hub/watch-contract.md` define the behaviour. One commit.

## WHERE

- `src/mcp_coder/cli/commands/watch.py` (new)
- `src/mcp_coder/cli/registry.py` (entry + `HELP_CATEGORIES`)
- `vulture_whitelist.py` (`_.execute_watch`, `_.validate_watch`, `_.configure_watch` in the registry block)
- `.importlinter` (`layered_architecture` `ignore_imports`: `mcp_coder.cli.commands.watch -> mcp_coder.hub.**` with a comment)
- `docs/cli-reference.md` (command-list row, `### watch` section ≤ ~70 lines)
- `docs/hub/watch-contract.md` (line 3: the name is `mcp-coder watch`; WX-37: `snapshot.repo_errors` → `snapshot.repos[name].error`; new row WX-39, status accepted: printed log lines and the stalled tail pass through `scrub_text`, the saved failed-build file is the unscrubbed cache copy)
- `docs/hub/architecture.md` (§2 table: one row for `mcp_coder.cli.commands.watch`)
- `tests/cli/commands/test_watch.py` (new)

## WHAT

```python
def configure_watch(parser: argparse.ArgumentParser) -> None
def validate_watch(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None
def execute_watch(args: argparse.Namespace) -> int

def parse_entries(text: str, repo: str | None, cwd: Path) -> list[tuple[str, RepoSection, int]]
    """--issues items → (name as passed, section, number); ValueError with a user message."""
```

Registry entry (in `COMMANDS`, after `coordinator`; name also in `HELP_CATEGORIES` "BACKGROUND DEVELOPMENT"):

```python
CommandEntry("watch", "Watch issues' builds and labels until something needs a look",
             handler=f"{_CMD}.watch:execute_watch", validate=f"{_CMD}.watch:validate_watch",
             configure=f"{_CMD}.watch:configure_watch")
```

## HOW

- Options: mutually exclusive `--issue` (`positive_int`) / `--issues`; `--epic` (`positive_int`), `--repo`, `--idle`/`--stall`/`--report` (`positive_float`, defaults 20/60/120), `--output` (`Path`), `--watch-only`, `--since` (`since_arg`), `--log-dir` (`Path`, default `.scratch`). No `--job`, `--limit`, `--interval` (WC-08).
- `validate_watch` (`parser.error` → exit 2): `--issue` with `--epic` or `--since`; `--repo` without `--issue`/`--issues`/`--epic`.
- `parse_entries`: split on `,`, strip, skip empty, dedupe by `(section, number)` keeping the first spelling; item `N` → `--repo`'s section (`resolve_repo_section(repo)`) else the git remote's (`get_repository_identifier(cwd)` then `resolve_repo_section(full_name)`, no fallback); item `owner/repo#N` → `resolve_repo_section("owner/repo")`; anything else → `--issues: invalid entry '<item>': expected N or owner/repo#N`. Unknown `owner/repo` → `<item>: no [coordinator.repos.*] section for <owner/repo>` (WC-63). `--issue N` uses the same resolution with a nameless entry (WC-39, WC-17).
- `execute_watch` order (all errors to stderr as `mcp-coder watch: error: <text>`, before any stdout line):
  1. no `get_github_token()` → 2 (WC-16);
  2. load the hub registry (`hub.core.repos.load_registry`, lazy import) once, before any resolution;
  3. resolve entries / `--epic` repo → 2 on `ValueError`. A named `--repo` section (no `/`) is looked up in `registry.errors` first: an error there → `--repo <section>: <error>` (e.g. `--repo other: repo_url missing`; `_load_ref` writes `repo_url missing`), exit 2, and `resolve_repo_section` is not called — it skips sections without `repo_url` and would only report "No coordinator section matches". `RepoSectionNotFoundError` is reported only when the registry has no error for that name. This gives the WC-17 text that names the repo and the missing part, taken from the registry (summary, "Decisions taken in this plan"), and WC-70's `--repo <name>: …` for a section without `repo_url`;
  4. config check of every used section with the same registry: a used section in `registry.errors` (e.g. an invalid `repo_url`, which `resolve_repo_section` does not parse when matched by section name) → `<section>: <error>`, `executor_job_path` missing → `<section>: executor_job_path missing` → 2 (WC-17);
  5. `create_jenkins_client()` raising `ValueError` → print its message, 3 (WC-06);
  6. `--output`: `tee_output(path)`; `FileExistsError` → `--output: <file> exists`, 2 (WC-09);
  7. build `WatchOptions` (entry key = `(RepoIdentifier.from_repo_url(section.repo_url).full_name, n)`; mode all: `repos` = registry refs with an `executor_job_path`) and `return run_watch(options)`.
- Around the run: `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` when available; `logging.disable(logging.ERROR)`, restored with `logging.disable(logging.NOTSET)` in `finally` (engine logs stay off stdout, decision 9). Catch `Exception` → stderr `mcp-coder watch: crashed: <exc>`, return 1 (else `run_command` returns 2).

## ALGORITHM (`execute_watch`)

```
if not get_github_token(): error("no GitHub token"); return 2
registry = load_registry()
if args.repo and "/" not in args.repo and args.repo in registry.errors:
    error(f"--repo {args.repo}: {registry.errors[args.repo]}"); return 2
try: entries, epic = resolve(args) except ValueError as e: error(e); return 2
if problems := config_problems(registry, entries, epic): error(problems); return 2
try: create_jenkins_client() except ValueError as e: error(e); return 3
with output_or_null(args.output) (FileExistsError → error; return 2): return run_watch(options)
```

## DATA

- Exit codes per the contract: 0 results, 2 arguments / token / config / `--output` exists / not in cache, 3 Jenkins, 1 crash.

## Tests (write first)

`tests/cli/commands/test_watch.py` (`run_watch` patched where only the start checks matter):
- WC-07, WC-08 via `main([...])`: exit 2, no stdout.
- WC-06 (no Jenkins config, blank `JENKINS_TOKEN`): exit 3, stderr names `JENKINS_TOKEN`.
- WC-09: existing file unchanged, exit 2, stderr `--output: <file> exists`.
- WC-10: `--output run/watch_1.out` creates the folder and holds exactly the stdout lines (a stub `run_watch` printing lines).
- WC-16, WC-17 (each missing part: no section, `--repo other` with no `repo_url` → stderr `--repo other: repo_url missing` and `resolve_repo_section` not reached, invalid `repo_url`, no `executor_job_path`), WC-63, WC-70 (each listed bad value), WC-39 (repo from a patched git remote: the `WatchOptions` passed to the patched `run_watch` hold the one nameless entry `("me/mcp_coder", 43)`; its output lines `label:`, `next:`, `RESULT: your-turn …` are asserted by the engine-side WC-39 test of step 7), WC-69 (spelling, dedupe, `--repo` wins, case-insensitive `owner/repo`).
- A crash inside `run_watch` → exit 1.
- The existing `tests/cli/test_help_anti_drift.py` and `tests/docs/test_cli_reference.py` pass with the new entry and section.
