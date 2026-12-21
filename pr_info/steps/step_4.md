# Step 4 — `run.toml` reader

## LLM prompt

> Read `pr_info/steps/summary.md` (design point 4) and this file (`pr_info/steps/step_4.md`); the
> `run.toml` fields and the parse-error rule are in `docs/hub/watch-contract.md`, section
> "Run folder". Write the tests first, then add `RunConfig`, `Handoff`, `parse_entry`,
> `parse_run_config` and `RunConfigReader` to `src/mcp_coder/hub/core/watch/run_state.py`.
> The reader never writes or deletes. No wiring into `EpicWatch` yet (step 7). One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/run_state.py`
- Tests: `tests/hub/core/watch/test_run_state.py`

## WHAT

```python
@dataclass(frozen=True)
class Handoff:
    issue: IssueKey
    kind: str          # "status-04", "status-07" or a failure label name

@dataclass(frozen=True)
class RunConfig:
    held: frozenset[IssueKey] = frozenset()
    merge: bool | None = None                 # None: config epic_run.merge decides
    merge_self: frozenset[IssueKey] = frozenset()
    handoffs_done: tuple[Handoff, ...] = ()
    added: tuple[IssueKey, ...] = ()          # file order
    declined: frozenset[IssueKey] = frozenset()

def parse_entry(text: str, epic_repo: str) -> IssueKey:
    """``"43"`` → ``(epic_repo, 43)``; ``"owner/repo#12"`` → ``("owner/repo", 12)``.

    Raises:
        ValueError: Anything else.
    """

def parse_run_config(text: str, epic_repo: str) -> RunConfig:
    """Parse ``run.toml``.

    Raises:
        ValueError: TOML error, unknown key, wrong type or bad entry (message names it).
    """

class RunConfigReader:
    """Re-reads ``run.toml`` when its mtime changes; keeps the last good values."""
    def __init__(self, path: Path, epic_repo: str) -> None: ...
    config: RunConfig                       # last good values; RunConfig() before any
    def read(self) -> str | None:
        """Refresh ``config``; return the ``note:`` text of a file that does not parse."""
```

## HOW

- `tomllib` (stdlib, already used by `utils/user_config.py`); `tomllib.TOMLDecodeError` is a
  `ValueError`.
- Entry regex reuses the CLI's `--issues` item shape: `(?:([^/#\s]+/[^/#\s]+)#)?(\d+)`, `fullmatch`.
- Keys are returned as spelled; `epic_run.run_set` (step 5) maps them to the registry spelling.
- Allowed keys: `held`, `merge`, `merge_self`, `handoffs_done`, `added`, `declined`.

## ALGORITHM

```
parse_run_config(text, repo):
    data = tomllib.loads(text); unknown = set(data) - ALLOWED → ValueError
    lists: each of held/merge_self/added/declined must be list[str] → parse_entry each
    merge: absent → None, else must be bool
    handoffs_done: list of tables with str "issue" (parse_entry) and str "kind"
    return RunConfig(...)

read():
    try mtime = path.stat().st_mtime_ns except FileNotFoundError: mtime = None
    if mtime == self._mtime: return None
    if mtime is None: self._mtime = None; self.config = RunConfig(); return None
    try text = path.read_text("utf-8") except OSError: return None        # mtime not stored: retried next step
    self._mtime = mtime
    try self.config = parse_run_config(text, repo) except ValueError as exc:
        return f"note: run.toml: {exc}; keeping the last good values"
    return None
```

## Tests (write first)

- `parse_entry`: `"43"`, `"owner/repo#12"`, invalid `"#12"`, `"a#b"`, `"12x"` → `ValueError`.
- `parse_run_config`: the contract's example file → expected `RunConfig`; empty text →
  `RunConfig()`; `merge` absent → `None`; unknown key, `held = 12`, `held = [12]`, `merge = "yes"`,
  `handoffs_done = [{ issue = "43" }]`, invalid TOML → `ValueError`.
- `RunConfigReader` (in `tmp_path`):
  - missing file → `RunConfig()`, no note;
  - valid file → values; unchanged mtime → no re-read (replace the file content without changing
    mtime via `os.utime` and check the old values stay);
  - half-written file (e.g. `held = ["4` cut off) after a good one → note returned once, `config`
    keeps the last good values; the same broken file on the next `read()` → no second note;
  - a fixed file afterwards → new values;
  - file deleted → `RunConfig()`.

## DATA

`RunConfig` (above); `read()` returns `None` or the note text without time stamp (the caller
prints it with `out.say`).
