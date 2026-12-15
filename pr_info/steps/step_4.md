# Step 4 — `describe` and `log_block` move to `jenkins_operations`

## LLM prompt

> Read `pr_info/steps/summary.md` (section "Shared helpers moved out of modules #1878 deletes") and this file, `pr_info/steps/step_4.md`. Implement only this step, test first. The old watcher's output must stay byte-identical: its existing tests in `tests/jenkins_tools/` must pass unchanged. `src/mcp_coder/jenkins_tools/watch.py` is at the 750-line limit: do not edit it. One commit.

## WHERE

- `src/mcp_coder/jenkins_operations/builds.py` (add `describe`)
- `src/mcp_coder/jenkins_operations/console_log.py` (add `LogBlock`, `log_block`)
- `src/mcp_coder/jenkins_tools/watch_output.py` (import `describe` instead of defining it; `list_line` keeps using it, so `watch.py`'s `from ...watch_output import Options, describe` keeps working)
- `src/mcp_coder/jenkins_tools/watch_labels.py` (`inspect_log` uses `log_block`)
- `tests/jenkins_operations/test_builds.py`, `tests/jenkins_operations/test_console_log.py` (extend)

## WHAT

```python
# builds.py
def describe(build: BuildInfo) -> str:
    """Return ``<status padded to 8> #<n>  <display name>``."""

# console_log.py
@dataclass(frozen=True)
class LogBlock:
    """The scan block of a saved log, as the watchers print it."""
    header: str               # "  log: <path> (<n> lines; <where>; error <n>, decision <n>, warning <n>)"
    change: str | None        # label_change of the scan, e.g. "a → b"; None without one
    lines: tuple[str, ...]    # "  <line no. right-aligned in 6>: <text>" ... then "  ... <n> more, see the log file"

def log_block(text: str, path: Path | str,
              clean: Callable[[str], str] | None = None) -> LogBlock: ...
```

## HOW

- `log_block` contains exactly the scan and formatting part of today's `inspect_log` (command section or "no command section, whole log scanned", counts per `LOG_PATTERNS` kind, `log_excerpt(matches, clean)`, the "more" line).
- `inspect_log` keeps its signature and return value; after saving it calls `log_block(text, target)` and prints `header`, then `f"  label: {change}"` when `change`, then each of `lines` — the same lines in the same order as today.
- `new_label(change)` stays the label `inspect_log` returns.

## ALGORITHM (`log_block`)

```
section = command_section(text)
matches = scan_log(text, *section) if section else scan_log(text)
where = f"command section: lines {a}-{b}" if section else "no command section, whole log scanned"
counts = ", ".join(f"{kind} {count of kind}" for kind, _ in LOG_PATTERNS)
excerpt = log_excerpt(matches, clean); lines = numbered excerpt lines + optional "more" line
return LogBlock(f"  log: {path} ({len(text.splitlines())} lines; {where}; {counts})", label_change(matches), lines)
```

## DATA

- `LogBlock` as above; `clean` is applied to the match lines only (the header holds no log text).

## Tests (write first)

- `describe` of a running and of an `unstable` build matches the contract's build-line format (`running  #7  …`, `unstable #7  …`).
- `log_block` on the existing `EXECUTOR_LOG` fixture: header with line count, section range and counts; `change` equals `label_change`; more than 25 matches gives the "more" line; `clean` is applied to match lines.
- Existing `inspect_log` / `list_line` tests stay green unchanged.
