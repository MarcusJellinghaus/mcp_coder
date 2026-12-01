# Step 6: `--issues` in `main()`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_6.md`) only. Write the tests first, then the code. Run
`run_format_code`, pylint, mypy and pytest (`-n auto`, unit markers excluded);
all must pass, existing tests unchanged. One commit.

## WHERE

- `tools/jenkins_watch.py` — `main()`; import `setup_issues`, `combined_pattern`
  from `jenkins_watch_issues` by name (tests monkeypatch `jenkins_watch.setup_issues`).
- `tests/tools/test_jenkins_watch_list.py` — append CLI tests.

## WHAT

```python
target = parser.add_mutually_exclusive_group()
target.add_argument("--issue", type=int, help=...)          # unchanged text
target.add_argument("--issues", metavar="N|OWNER/REPO#N[,...]",
    help="watch these issues (list mode, also with one entry); only issues in "
         "bot steps or status-10 - a human step returns your-turn at once")
parser.add_argument("--repo", help="coordinator section name (not owner/repo): "
    "display-name prefix with --issue, the repo of bare N with --issues")
```

## HOW

- `--issue` with `--issues` → argparse error (mutually exclusive group, exit 2).
- `--repo` check: `if args.repo and args.issue is None and args.issues is None:
  parser.error("--repo needs --issue or --issues")`.
- `--since` check logic unchanged (it rejects `--issue`, `--list`, `--inspect` only) → `--since` works with `--issues`.
  Update its texts: help (jenkins_watch.py:532, now "all builds only: …") →
  "all builds or --issues: first report each issue's unresolved failure …";
  error → "--since works only when watching all builds or --issues (not with
  --issue, --list or --inspect)".
- `if args.issues is not None and (args.list or args.inspect is not None):
  parser.error("--issues: watch mode only, not with --list or --inspect")`.
- After `job = args.job or configured_executor_job()`: for `--issues`,
  `watch_list, notes = setup_issues(args.issues, args.repo, job, Path.cwd())`,
  `ValueError` → `parser.error(str(e))`; `pattern = combined_pattern(watch_list.entries)`.
  This happens before `tee_output` (no output, exits 2 on error).
- Inside the tee block (list mode): print each note with `say`, build `Options`
  as today (`issue=None`, `pattern=pattern`), call
  `watch(client, options, issues=watch_list)`; `github_setup` is not called.
  Same exit codes (3 for `jenkins-error` / `JenkinsError`, else 0).
- `--issue` path untouched: `github_setup(args.issue, args.repo)` with an int,
  `watch(client, options, github=github)`.
- Usage block in the module docstring: add the `--issues` line (the full
  docstring update is step 7).

## ALGORITHM

```
args = parse; checks above
job = args.job or configured_executor_job()
if args.issues: try (wl, notes) = setup_issues(...) except ValueError: parser.error; pattern = combined_pattern(wl.entries)
else: pattern = issue_pattern(...) if args.issue else None
with tee: ... if args.issues: for n in notes: say(n); return code(watch(client, options, issues=wl))
```

## DATA

No new return values.

## Tests

- `--issue 1 --issues 2` → exit 2.
- `--issues 1 --list` and `--issues 1 --inspect 7` → exit 2.
- `--repo x --issues 1` accepted (fake `setup_issues` receives `"1", "x", job, cwd`).
- `setup_issues` raising `ValueError` → exit 2, `make_client` not called.
- `--help` text of `--since` mentions `--issues`.
- `--issues 1490 --since 30` → `watch` receives `options.since == 30` and `issues=` the fake list; `github_setup` not called.
- notes printed before the watch; `--output` copies them.
- `jenkins-error` with `--issues` → exit 3.
