# Step 1 — Detailed INFO log file in Jenkins executor builds

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) with TDD: write the tests first, then the code, and
make all checks pass. One commit for the whole step.

## Precondition

The installed `mcp_coder_utils` must have the dual-sink file sink:
`setup_logging(log_level, log_file=None, console_level=None)` and
`JsonFormatter(..., timestamp=True)` in `mcp_coder_utils/log_utils.py`. Check
this with `get_library_source("mcp_coder_utils.log_utils.setup_logging")`. If
either is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/utils/log_utils.py`
- `src/mcp_coder/cli/main.py`
- `tests/conftest.py`
- `tests/utils/test_log_utils_shim.py`
- `tests/cli/test_main.py`
- `docs/architecture/logging.md`

## WHAT

### `utils/log_utils.py`

```python
logger = logging.getLogger(__name__)

def setup_logging(
    log_level: str, log_file: str | None = None, console_level: str | None = None
) -> None:
    """Configure logging; a file that cannot be opened falls back to console-only."""
```

### `cli/main.py`

```python
def _detailed_log_file(workflow: str | None) -> str | None:
    """Path of the detailed INFO log file of a Jenkins executor run, or None."""
```

### `tests/conftest.py`

```python
@pytest.fixture(autouse=True)
def _no_jenkins_build_url() -> Generator[None, None, None]:
    """Remove BUILD_URL so main() never writes the Jenkins log file in tests."""
```

## HOW

- Shim: forward `console_level` to `_upstream_setup_logging(log_level, log_file, console_level)`.
  The existing third-party suppression runs afterwards, in both paths.
- `main()`: keep the hyphenated command in a variable `workflow`. It is the
  value already passed to `set_workflow`, and `None` when there is no command.
  Replace `setup_logging(log_level)` with:
  ```python
  log_file = _detailed_log_file(workflow)
  if log_file:
      setup_logging("INFO", log_file, console_level=log_level)
  else:
      setup_logging(log_level)
  ```
  The no-file path must stay exactly `setup_logging(log_level)`, because four
  existing tests assert `assert_called_once_with("<LEVEL>")`.
  `args.log_level = log_level` stays unchanged.
- New imports in `main.py`: `os`, `from datetime import UTC, datetime`, `from pathlib import Path`.
- Fixture: follow the style of `tests/conftest.py`. Use `with patch.dict(os.environ):`,
  then `os.environ.pop("BUILD_URL", None)`, then `yield`. Do not use
  `monkeypatch`: its teardown order clashes with `cleanup_test_artifacts`. Say
  so in the docstring, as `_resolvable_formatter` does. The docstring also says
  why the fixture exists: pytest started inside an executor build sees
  `BUILD_URL` and `MCP_CODER_PROJECT_DIR`.

## ALGORITHM

Shim:
```
try: _upstream_setup_logging(log_level, log_file, console_level)
except OSError as exc:
    _upstream_setup_logging(console_level or log_level)          # console only
    logger.log(OUTPUT, "Detailed log file not written (%s): %s", log_file, exc)
apply the third-party logger levels (unchanged)
```

`_detailed_log_file`:
```
project_dir = os.environ.get("MCP_CODER_PROJECT_DIR")
if not workflow or not os.environ.get("BUILD_URL") or not project_dir: return None
if not Path(project_dir).is_dir(): return None        # stale variable: create nothing
stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
return str(Path(project_dir) / "logs" / f"mcp_coder_{workflow}_{stamp}_{os.getpid()}.jsonl")
```

## DATA

- `_detailed_log_file` returns `None` or e.g.
  `<project_dir>/logs/mcp_coder_gh-tool-set-status_20261214T101500Z_4242.jsonl`.
- File records are upstream's JSON lines with keys `asctime, levelname, name,
  message, module, funcName, lineno, timestamp` (`timestamp` = aware UTC ISO 8601).

## Tests (write first)

`tests/utils/test_log_utils_shim.py`:

- `test_file_and_console_at_independent_levels(tmp_path)`:
  - Call `setup_logging("INFO", str(tmp_path / "x.jsonl"), console_level="OUTPUT")`,
    then log an INFO record.
  - The file holds one JSON line containing that message.
  - Its `timestamp` parses with `datetime.fromisoformat` and is timezone-aware.
  - The root console handler set up by upstream has level `OUTPUT`. Select it as
    a handler with `_mcp_coder_utils_handler` set that is not a `FileHandler`.
- `test_failing_file_open_falls_back_to_console(tmp_path, caplog)`:
  - Make `log_file` a path under a regular file (`tmp_path/"f"` written, then
    `tmp_path/"f"/"x.jsonl"`); `os.makedirs` raises `OSError`. No patching.
  - Expect: no exception; no marked `FileHandler` on root; one marked console
    handler at `OUTPUT`; a record at level `OUTPUT` whose message contains
    `Detailed log file not written`.

`tests/cli/test_main.py`, new class `TestDetailedLogFile`:

- Each test sets its environment with `patch.dict(os.environ, {...})`.
- Both variables set, `MCP_CODER_PROJECT_DIR=tmp_path`, workflow `"gh-tool-set-status"`:
  - the path's parent is `tmp_path / "logs"`;
  - the name matches `^mcp_coder_gh-tool-set-status_\d{8}T\d{6}Z_<os.getpid()>\.jsonl$`.
- `BUILD_URL` set, `MCP_CODER_PROJECT_DIR` popped (coordinator-like) → `None`.
- `MCP_CODER_PROJECT_DIR` points to a missing directory → `None`, and that
  directory still does not exist.
- `workflow=None` (no command) → `None`.
- No `BUILD_URL` (the autouse fixture) → `None`.
- Wiring:
  - Set both variables (`tmp_path`). Patch `mcp_coder.cli.main.setup_logging`,
    `execute_verify` (`return_value=0`) and `ensure_truststore`.
  - Run argv `["mcp-coder", "--log-level", "OUTPUT", "verify"]`.
  - Expect `setup_logging` called once with `("INFO", <path>, console_level="OUTPUT")`,
    where `<path>` contains `mcp_coder_verify_`.

The four existing `assert_called_once_with("<LEVEL>")` tests stay unchanged and
must pass.

## Docs

`docs/architecture/logging.md`: add a section "Detailed log file (Jenkins)".
It covers:
- the gate (`BUILD_URL` and an existing `MCP_CODER_PROJECT_DIR`; never local
  runs, never the coordinator job);
- the location and file name;
- INFO level, JSON lines with the UTC `timestamp` key;
- that the console keeps `--log-level`;
- the fallback (console only, one OUTPUT notice, the command continues);
- that target repos must gitignore `logs/` (`init` writes `/logs/`).

## Commit

`feat(logging): detailed INFO log file in Jenkins executor builds`
