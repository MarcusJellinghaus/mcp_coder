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

## Probe used for the "Before" table
`import mcp_coder.cli.main as m` binds the `main` function re-exported by `mcp_coder.cli`, not the
module, so the child script uses `importlib.import_module`. The test prints its result (shown by the
pytest tool's captured-output display).

```python
import json
import platform
import sys

from mcp_coder.utils.subprocess_runner import execute_subprocess

SCRIPT = r'''
import sys, json, time, importlib
t0 = time.perf_counter()
import mcp_coder
t1 = time.perf_counter()
m = importlib.import_module("mcp_coder.cli.main")
t2 = time.perf_counter()
sys.argv = ["mcp-coder", *json.loads(sys.argv[1])]
try:
    try:
        m.main()
    except SystemExit:
        pass
finally:
    names = list(sys.modules)
    counts = {
        "import_mcp_coder_s": t1 - t0,
        "cli_main_own_s": t2 - t1,
        "mcp_coder_modules": sum(1 for n in names if n == "mcp_coder" or n.startswith("mcp_coder.")),
        "cli_commands_modules": sum(1 for n in names if n.startswith("mcp_coder.cli.commands.")),
        "workflows_modules": sum(1 for n in names if n.startswith("mcp_coder.workflows.")),
        "third_party_top_level": len(
            {
                t
                for t in ({n.split(".")[0] for n in names} - set(sys.stdlib_module_names) - {"mcp_coder", "__main__"})
                if not t.startswith("_")
            }
        ),
    }
    print("RESULT " + json.dumps(counts))
'''

ARGVS = [["--version"], ["--help"], ["check", "file-size", "--help"]]


def _run(argv: list[str]) -> dict[str, float]:
    result = execute_subprocess([sys.executable, "-c", SCRIPT, json.dumps(argv)])
    assert result.return_code == 0, result.stderr
    lines = [ln for ln in result.stdout.splitlines() if ln.startswith("RESULT ")]
    assert lines, result.stdout + result.stderr
    return json.loads(lines[-1][len("RESULT ") :])


def test_startup() -> None:
    rows = {}
    for argv in ARGVS:
        runs = [_run(argv) for _ in range(3)]
        rows[" ".join(argv)] = {
            "import_mcp_coder_s": min(r["import_mcp_coder_s"] for r in runs),
            "cli_main_own_s": min(r["cli_main_own_s"] for r in runs),
            "counts_per_run": [
                [r["mcp_coder_modules"], r["cli_commands_modules"],
                 r["workflows_modules"], r["third_party_top_level"]]
                for r in runs
            ],
        }
    print(json.dumps({
        "machine": f"{platform.system()} {platform.release()} ({platform.version()}), "
        f"Python {platform.python_version()}",
        "rows": rows,
    }, indent=2))
```

Run: `run_pytest_check(extra_args=["-p", "no:cacheprovider", "-s", "-o", "addopts=", ".scratch/test_probe_1766_startup.py"], timeout_seconds=300)`.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only: write the scratch
> probe `.scratch/test_probe_1766_startup.py` as described, run it with pytest (`-p no:cacheprovider -s`
> plus the probe path), and write the "Before" table to `pr_info/startup_measurements.md`.
> Do not change any source or test file. Delete the probe file afterwards. If the probe cannot run
> (e.g. `mcp-coder` fails to start), write one line to `pr_info/.blocked.txt` and stop.
