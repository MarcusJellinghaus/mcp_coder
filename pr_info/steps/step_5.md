# Step 5 — Console-log cache module

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Write the tests first, then the code. Tests use `tmp_path` only and never
> touch the real user folder. Run all checks, then make exactly one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/log_cache.py` (new)
- `tests/jenkins_operations/test_log_cache.py` (new)
- `tach.toml`: module comment of `mcp_coder.jenkins_operations`

## WHAT

```python
CACHE_DIR_NAME = "jenkins_logs"
MAX_AGE = timedelta(days=14)

class LogCache:
    """Console logs of finished builds, one file per job path and build number."""

    def __init__(self, root: Path) -> None: ...          # stores root, deletes old files
    def path(self, job_path: str, number: int) -> Path: ...
    def get(
        self,
        job_path: str,
        number: int,
        finished: bool,
        fetch: Callable[[str, int], str],
    ) -> str: ...

def open_log_cache() -> LogCache:
    """Return the cache under ~/.mcp_coder/jenkins_logs."""
```

## HOW

- Imports: `os`, `time`, `uuid`, `logging`, `urllib.parse.quote`,
  `mcp_coder.utils.user_app_data.get_user_app_data_dir`, and `save_log` from
  `.log_files` (byte-exact writer). No other package import (tach:
  `jenkins_operations` depends on `utils` only).
- `open_log_cache()` → `LogCache(get_user_app_data_dir("mcp_coder") / CACHE_DIR_NAME)`.
- Nothing is created when the cache opens. The folder is created on the first write.
- `tach.toml`, `[[modules]] path = "mcp_coder.jenkins_operations"`: change
  the comment line "Independent of git/github; uses utils only for logging
  and user config." to "Independent of git/github; uses utils only for
  logging, user config and the user app data folder (log_cache)." No
  `depends_on` change (`mcp_coder.utils` is already listed).
- Module docstring:
  - running builds are never cached;
  - files are deleted only on open, after `MAX_AGE` (a long-running process
    cleans on restart);
  - writes are atomic because hub threads and separate watch processes share
    the folder;
  - the Windows `PermissionError` rules.

## ALGORITHM

```
__init__: self.root = root; cutoff = time.time() - MAX_AGE.total_seconds()
    if root.is_dir(): for f in root.iterdir():
        try: if f.stat().st_mtime < cutoff: f.unlink()
        except OSError: continue                       # PermissionError, already gone

path: return self.root / f"{quote(job_path, safe='')}_{number}.txt"

get: if not finished: return fetch(job_path, number)   # running: never cached
    try: with path.open(encoding="utf-8", newline="") as f: return f.read()
    except (OSError, UnicodeDecodeError): pass          # FileNotFoundError = miss
    text = fetch(job_path, number); self._write(path, text); return text

_write: try: root.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp"); save_log(tmp, text)
        try: os.replace(tmp, path)
        except PermissionError: tmp.unlink(missing_ok=True)   # another writer won
    except (OSError, UnicodeEncodeError): logger.debug(...)   # never fails the read
```

## DATA

`get` returns the console log text. A cached read returns exactly the string
`fetch` returned (CRLF and lone CR kept).

## Tests (write first)

All tests use `LogCache(tmp_path / "logs")`.

- **Fetch once:** `get(..., finished=True, fetch)` twice → `fetch` called
  once; both results are equal.
- **Running never cached:** `finished=False` twice → `fetch` called twice,
  and no file under root.
- **Byte-exact:** text with `"\r\n"` and a lone `"\r"` and `"→"` → a second
  `get` returns an identical string. The file bytes equal `text.encode("utf-8")`.
- **Keys:** `path("A/B", 1) != path("A_B", 1)`; `path("A", 12) != path("A_1", 2)`.
  The name contains no `/` or `\`.
- **Cleanup:** a file with mtime 15 days old (`os.utime`) is deleted on
  `LogCache(root)`; a 1-day-old file stays; a missing root doesn't raise.
- **Cleanup tolerance:** patch `Path.unlink` to raise `PermissionError` →
  the constructor doesn't raise.
- **Replace race:** patch `os.replace` (`mcp_coder.jenkins_operations.log_cache.os.replace`)
  to raise `PermissionError` → `get` returns the fetched text, and no `.tmp`
  file is left.
- **Read miss:** delete the cached file between two `get` calls → `fetch`
  is called again.
- **Write failure:** a root that is a file (`tmp_path / "f"` written first)
  → `get` still returns the text.
- **Location:** monkeypatch `log_cache.get_user_app_data_dir` with a fake
  that records its argument and returns `tmp_path`, so nothing touches the
  real folder. Assert `open_log_cache().root == tmp_path / "jenkins_logs"`
  (a literal path, not the patched function's return value) and that the
  fake was called exactly once, with `"mcp_coder"`.

## Commit

`feat(jenkins): add console-log cache for finished builds`
