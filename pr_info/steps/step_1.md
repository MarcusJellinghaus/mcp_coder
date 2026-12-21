# Step 1 — Log fetching plumbing and the save-and-scan split

No visible output change in this step: every existing watch test keeps passing
unchanged. See `pr_info/steps/summary.md` (design changes 1 and 2).

## LLM prompt

> Read `pr_info/steps/summary.md` and implement `pr_info/steps/step_1.md` only.
> Write the tests first, then the code. Keep the change minimal; do not add the
> new log blocks yet (steps 2 and 3). One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/builds.py`
- `src/mcp_coder/hub/core/watch/base.py`
- `src/mcp_coder/hub/core/watch/epic_watch.py`
- `src/mcp_coder/hub/core/watch/run.py`
- `tests/hub/core/watch/harness.py`
- `tests/hub/core/watch/test_run.py`

## Tests first (`tests/hub/core/watch/test_run.py`)

1. `test_default_log_fetch_creates_the_client_on_first_use(monkeypatch, tmp_path)`:
   - monkeypatch `mcp_coder.hub.core.watch.builds.create_jenkins_client` with a
     factory that records each call and returns a fake whose
     `get_console_output(job, n)` returns `f"{job} #{n}"`;
   - `watch = run_module.create_watch(ISSUE, **kwargs)` (kwargs as in
     `test_create_watch_picks_the_epic_watch_for_mode_epic`) → factory not called;
   - `watch.fetch_log("J", 7) == "J #7"`, `watch.fetch_log("J", 8) == "J #8"` →
     factory called exactly once.
2. `test_create_watch_passes_the_log_fetch(tmp_path)`: a given `fetch_log`
   function is the `fetch_log` attribute of both the `Watch` (mode `issue`) and
   the `EpicWatch` (mode `epic`).

## WHAT / HOW

### `builds.py`

```python
from mcp_coder.jenkins_operations.client import JenkinsClient, create_jenkins_client

LogFetch = Callable[[str, int], str]
"""``fetch(job_path, number)`` → console log text."""

def jenkins_console_output() -> LogFetch:
    """Return a log fetch whose Jenkins client is created on its first call."""

def save_and_scan(
    build: BuildInfo, text: str, log_dir: Path, saved_at: datetime
) -> LogBlock:
    """Save ``text`` to ``log_dir`` (created when missing); return its scrubbed block.

    Raises:
        OSError: The folder or the file cannot be written.
    """
```

ALGORITHM `jenkins_console_output`:
```
clients: list[JenkinsClient] = []
def fetch(job_path, number):
    if not clients: clients.append(create_jenkins_client())   # ValueError propagates, not cached
    return clients[0].get_console_output(job_path, number)
return fetch
```

ALGORITHM `save_and_scan`:
```
target = log_dir / watch_log_filename(build.number, build.display_name, saved_at)
log_dir.mkdir(parents=True, exist_ok=True)
save_log(target, text)                      # unscrubbed, byte-exact (WX-39)
return log_block(text, target, clean=scrub_text)
```

`failed_log_lines` keeps its signature and output. New body:
```
source = cache.path(...); label = [label_line] if label_line is not None else []
if not source.is_file(): return [NOT_IN_CACHE, *label]
try:
    text = source.read with encoding="utf-8", errors="replace", newline=""
    block = save_and_scan(finished.build, text, log_dir, saved_at)
except OSError as exc: return [_download_failed(exc), *label]
return [block.header, *label, *block.lines]
```
Drop the `shutil` import. The saved file stays byte-identical to the cache file
(both written by `save_log`), so WC-40's byte comparison still holds. Update the
module docstring: a failed build's log is the cached file, saved and scanned;
mention that the watch downloads logs of findings and start-check problems
(steps 2 and 3) through `fetch_log`.

### `base.py`

`WatchBase.__init__(self, options, *, log_cache, labels, registry, fetch_log: LogFetch | None = None)`:
`self.fetch_log = fetch_log if fetch_log is not None else jenkins_console_output()`.
Docstring: the log fetch downloads a log missing from the cache; the default
creates its Jenkins client only when a log is fetched. If pylint's argument
limit is hit, add `# pylint: disable=too-many-arguments` on the `def` as
elsewhere in this package.

### `epic_watch.py`

`EpicWatch.__init__` gains `fetch_log: LogFetch | None = None` and passes it to
`super().__init__`. With `fetch_log` it has six arguments counting `self`
(pylint's default limit is 5): add `# pylint: disable=too-many-arguments` on
the `def`, as for `WatchBase.__init__`.

### `run.py`

`create_watch(options, *, log_cache, labels, registry, fetch_log: LogFetch | None = None) -> Watch`
passes `fetch_log` to the class. `run_watch` is unchanged.

### `tests/hub/core/watch/harness.py`

`WatchHarness.__init__` passes `fetch_log=self.jenkins.get_console_output` to
`create_watch`.

## DATA

- `LogFetch = Callable[[str, int], str]`
- `save_and_scan` → `LogBlock(header, change, lines)` from
  `jenkins_operations/console_log.py`.

## Done when

The two new tests pass and the existing `tests/hub/core/watch/` tests pass
unchanged.
