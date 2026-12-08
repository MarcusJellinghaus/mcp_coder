# Step 6 — `watch_cli.py`: `--epic N`, usage texts

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 6 only: tests first, then the
code. Run mypy, ruff and pytest (`extra_args=["-n", "auto"]`), format, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch_cli.py`
- `src/mcp_coder/jenkins_tools/watch.py` (docstring "Usage:" block only)
- `tools/jenkins_watch.py` (docstring), `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat` (usage comment line)
- `tests/jenkins_tools/test_watch_cli.py`

## WHAT

```python
parser.add_argument(
    "--epic", type=int, metavar="N",
    help="watch the epic's sub-issues at a bot step or status-10 (epic mode): one EVENT: line "
    "per issue, ends at RESULT: done <epic>; --issues adds children in other repos",
)
```

Hand-written checks (`--epic` can't join the `--issue` / `--issues` mutually exclusive group):
- `--epic` with `--issue` → `parser.error("--epic: not with --issue")`;
- `--epic` with `--list` / `--inspect` → `parser.error("--epic: watch mode only, not with --list or --inspect")`;
- the `--repo` check accepts `--epic`: `parser.error("--repo needs --issue, --issues or --epic")`;
- `--since` already accepts `--epic` (it rejects only `--issue`, `--list`, `--inspect`); update its help
  text to "all builds, --issues or --epic".

Help texts (Scope 6, `--help`):
- `--repo`: "... the repo of bare N with --issues and of --epic N";
- `--watch-only`: add "; with --epic the start read still runs" (epic mode skips only the start check,
  never the GitHub read).

Setup:

```python
epic: Epic | None = None
if args.epic is not None:
    try:
        epic, watch_list, notes = setup_epic(args.epic, args.issues, args.repo, job, Path.cwd())
    except ValueError as e:
        parser.error(str(e))          # also: no GitHub token → exit 2
    pattern = None                    # watch() derives it from the candidates
elif args.issues is not None:
    ...                               # unchanged
```

`watch(client, options, issues=watch_list, log_cache=log_cache, epic=epic)` (notes printed as today).

Usage lines (watch.py docstring, `tools/jenkins_watch.py`):

```
    python tools/jenkins_watch.py --epic N [--issues OWNER/REPO#N[,...]] [--repo NAME]
        [--job PATH] [--interval SECONDS] [--idle MINUTES] [--stall MINUTES]
        [--report MINUTES] [--watch-only] [--output FILE] [--since MINUTES|HH:MM[:SS]]
```

`.sh` / `.bat` comment: add `| --epic N [--issues ...] [--repo NAME]` to the alternatives.

## DATA

Exit codes unchanged: 0 for every `RESULT:` except `jenkins-error` (3); 2 for bad arguments and
for `--epic` without a GitHub token.

## Tests (first) — `test_watch_cli.py`

- `--epic 7 --issue 7`, `--epic 7 --list`, `--epic 7 --inspect 1` → exit 2 (`SystemExit` code 2);
- `--repo X --epic 7` passes the `--repo` check; `--repo X` alone still exits 2;
- `--epic 7 --issues owner/other#3 --since 10` → `setup_epic` (monkeypatched) gets `(7, "owner/other#3", None, ...)`
  and `watch` (monkeypatched) gets `epic=` and `Options(pattern=None, since=10.0)`;
- `setup_epic` raising `ValueError` → exit 2.
