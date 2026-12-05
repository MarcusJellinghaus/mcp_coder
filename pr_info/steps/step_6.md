# Step 6 — Jenkins watch uses the console-log cache

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Watch output (printed lines, `--log-dir` snapshots, `RESULT:` lines) must
> not change. Existing tests in `tests/jenkins_tools/` change only by the
> autouse fixture and the `fake_watch` signature edits listed here. New tests
> go into a new file. Write the tests first, then the code. Run all checks,
> then make exactly one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch_labels.py`: `inspect_log`
- `src/mcp_coder/jenkins_tools/watch.py`: `watch`
- `src/mcp_coder/jenkins_tools/watch_cli.py`: `main`
- `tests/jenkins_tools/conftest.py`: autouse fixture
- `tests/jenkins_tools/test_watch_cli.py`, `test_watch_list.py`: `fake_watch` signatures
- `tests/jenkins_tools/test_watch_log_cache.py` (new)

## WHAT

```python
# watch_labels.py
def inspect_log(client, job_path, number, log_dir, display_name="", saved_at=None,
                fetch: Callable[[str, int], str] | None = None) -> tuple[bool, str | None]
    # text = (fetch or client.get_console_output)(job_path, number); rest unchanged

# watch.py
def watch(client, options, sleep=..., now=..., github=None, utcnow=..., issues=None,
          log_cache: LogCache | None = None) -> str
```

## HOW

- `watch.py` imports `LogCache` from `mcp_coder.jenkins_operations.log_cache`.
- Inside `watch()`:
  - `list_builds()` stores its listing in a `nonlocal latest: list[BuildInfo]`.
    It does this before `poll()` inspects the changed builds, so a
    just-finished build is seen as finished.
  - New closure `download(job_path, number) -> str`.
  - `inspect(build)` passes `fetch=download`.
  - `look_back(...)` gets `download` instead of `client.get_console_output`.
  - `stalled_build` keeps `client.get_console_output`: it only reads running
    builds.
- `watch_cli.main`:
  - imports `open_log_cache` (`from mcp_coder.jenkins_operations.log_cache import open_log_cache`);
  - after the `--inspect` and `--list` branches, `log_cache = open_log_cache()`;
  - passes `log_cache=log_cache` to both `watch(...)` calls;
  - `--inspect` still calls `inspect_log` without `fetch` (no cache).
- Update the docstring of `watch` with the new argument. In the module
  docstring, add one sentence: finished builds' logs are read through the
  shared cache.

## ALGORITHM

```
def download(job_path, number):
    if log_cache is None: return client.get_console_output(job_path, number)
    finished = any(b.job_path == job_path and b.number == number
                   and b.status != "running" for b in latest)
    return log_cache.get(job_path, number, finished, client.get_console_output)
```

## Test edits allowed in existing files

- `tests/jenkins_tools/conftest.py`: autouse fixture
  ```python
  @pytest.fixture(autouse=True)
  def _no_log_cache(monkeypatch: pytest.MonkeyPatch) -> None:
      """Keep watch_cli.main off the real ~/.mcp_coder/jenkins_logs."""
      monkeypatch.setattr(watch_cli, "open_log_cache", lambda: None)
  ```
  Add `_._no_log_cache` to `vulture_whitelist.py` next to the other autouse
  fixtures, if vulture flags it.
- `test_watch_cli.py`: the two `fake_watch(*_: object, github: object = "missing")`
  get `**__: object`.
- `test_watch_list.py`: `fake_watch(_: object, options: Any, **kwargs: Any)`
  → `fake_watch(_: object, options: Any, log_cache: object = None, **kwargs: Any)`,
  so `kwargs == {"issues": ...}` still holds.

## Tests (write first, `tests/jenkins_tools/test_watch_log_cache.py`)

Reuse `build`, `client_listing`, `FakeClock` and `label_log` from
`tests.jenkins_tools.test_watch`.

- **Finished build read once:** a listing where #1 has already finished,
  `[build(1, "success")]`, and a `LogCache(tmp_path / "cache")`. (A start
  with `build(1, "running")` would not work: the start-up stall check,
  `stalled_build(previous)`, fetches a running build's log.)
  - Run `watch(..., log_cache=cache)` until it ends (`idle`).
  - `client.get_console_output` is called exactly once, with
    `("Windows-Agents/Executor", 1)`: the start check's inspection.
  - A second `cache.get("Windows-Agents/Executor", 1, True, fetch)` doesn't
    call `fetch` and returns the same text.
- **Running build never cached:** a heartbeat run (`report` small) with
  `build(1, "running")` → no file in the cache folder.
- **Same output with and without a cache:** run the same scenario twice,
  with `log_cache=None` and with a cache, each with its own log dir
  (`tmp_path / "plain"`, `tmp_path / "cached"`).
  - Normalise captured stdout before comparing: strip the `[HH:MM:SS] `
    line prefixes and replace the saved-log path of each `log:` line, e.g.
    `re.sub(r"log: .*?jenkins_log_\S*?_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.txt", "log: <file>", out)`
    (the file name carries `datetime.now()`). The normalised outputs are equal.
  - `--log-dir` files: `sorted(p.read_bytes() for p in dir.glob("jenkins_log_*.txt"))`
    is equal for both dirs, and so is the number of files. File names are
    not compared.
- **look_back uses the cache:** `--since` scenario with one finished build
  carrying a failure label → the result is `unresolved`, and the log file
  is in the cache.
- **watch_cli passes the cache:**
  - monkeypatch `watch_cli.open_log_cache` to return a sentinel and
    `watch_cli.watch` to record kwargs → `kwargs["log_cache"] is sentinel`;
  - with `--inspect 7`, `open_log_cache` is not called.

## Commit

`feat(jenkins): read finished build logs through the console-log cache in watch`
