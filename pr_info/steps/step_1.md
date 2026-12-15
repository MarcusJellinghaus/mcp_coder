# Step 1 — Baseline startup measurement

## Goal
Record today's startup cost **before any code change**, so the PR can show before / after
(acceptance criterion). No source change in this step.

## WHERE
- Probe (not committed): `.scratch/test_probe_1766_startup.py`
- Result (committed): `pr_info/startup_measurements.md`

## WHAT
A pytest probe that, for each of `["--version"]`, `["--help"]`, `["check", "file-size", "--help"]`,
starts a fresh interpreter (`mcp_coder.utils.subprocess_runner.execute_subprocess([sys.executable, "-c", SCRIPT, argv_json])`,
same pattern as `TestFaulthandlerSafetyNet` in `tests/cli/test_main.py`) and prints one result line.

## ALGORITHM (child script)
```
t0 = perf_counter(); import mcp_coder; t1 = perf_counter()
import mcp_coder.cli.main as m; t2 = perf_counter()
sys.argv = ["mcp-coder", *json.loads(sys.argv[1])]
try: m.main()  except SystemExit: pass
finally: print("RESULT " + json.dumps(counts))   # last stdout line
```

## DATA
`counts` = `{"import_mcp_coder_s": t1-t0, "cli_main_own_s": t2-t1,
"mcp_coder_modules": n, "cli_commands_modules": n, "workflows_modules": n, "third_party_top_level": n}`
- `cli_commands_modules`: names starting with `mcp_coder.cli.commands.`
- `workflows_modules`: names starting with `mcp_coder.workflows.`
- `third_party_top_level`: `{name.split(".")[0] for name in sys.modules} - sys.stdlib_module_names - {"mcp_coder", "__main__"}` minus names starting with `_`

Run each argv 3 times; report the minimum times and the module counts.

`pr_info/startup_measurements.md`:
```markdown
# Startup measurements (#1766)

Machine: <OS, Python version>. Times: min of 3 fresh interpreters.

## Before
| argv | import mcp_coder (s) | cli.main own (s) | mcp_coder modules | cli.commands.* | workflows.* | third-party top-level |
|---|---|---|---|---|---|---|
| --version | … |
| --help | … |
| check file-size --help | … |

## After
(filled in by step 16)
```

## Tests
None (measurement only). Keep the probe code in this step file as the reference: step 16 recreates the
same probe for the "After" table.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only: write the scratch
> probe `.scratch/test_probe_1766_startup.py` as described, run it with pytest (`-p no:cacheprovider -s`
> plus the probe path), and write the "Before" table to `pr_info/startup_measurements.md`.
> Do not change any source or test file. Delete the probe file afterwards. If the probe cannot run
> (e.g. `mcp-coder` fails to start), write one line to `pr_info/.blocked.txt` and stop.
