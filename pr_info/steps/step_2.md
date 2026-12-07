# Step 2 — Launch log: one line per outcome, `skipped` only on change

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/cycles/launch_log.py`
- New: `tests/hub/core/cycles/test_launch_log.py`

## WHAT

```python
LOGGER_NAME = "mcp_coder.hub.launch"
logger = logging.getLogger(LOGGER_NAME)

def format_outcome(outcome: LaunchOutcome) -> str:
    """Return ``<repo>[#<n>] <kind>[: reason]``; ``issue=None`` → no ``#<n>``."""

class LaunchLog:
    """Logs launch outcomes; a ``skipped`` outcome only when it changed vs. the previous call."""

    def __init__(self) -> None:
        self._last_skipped: frozenset[tuple[str, int | None, str]] = frozenset()

    def emit(self, outcomes: Sequence[LaunchOutcome]) -> None:
        """Log one INFO line per outcome; repeated ``skipped`` outcomes are left out."""
```

`LaunchOutcome` is imported from `mcp_coder.workflows.vscodeclaude.types`.

## ALGORITHM

```
format: text = outcome.repo + (f"#{outcome.issue}" if outcome.issue is not None else "")
        text += f" {outcome.kind}" + (f": {outcome.reason}" if outcome.reason else "")

emit:   seen = set()
        for o in outcomes:
            if o.kind == "skipped":
                key = (o.repo, o.issue, re.sub(r"\d+", "N", o.reason) if o.issue is None else o.reason)
                seen.add(key)
                if key in self._last_skipped: continue
            logger.info("%s", format_outcome(o))
        self._last_skipped = frozenset(seen)
```

- Repo-level outcomes (`issue=None`) are only capacity skips, so stripping their
  digits implements "a changed capacity count alone does not re-log".
- Issue-level reasons (HOLD, cleanup SKIP, delete failed (queued)) are compared
  as they are.

## DATA

- `format_outcome` → `str`.
- `LaunchLog.emit` → `None`. Its memory is replaced by the `skipped` keys of the
  last call.

## Tests (write first, `caplog` on `mcp_coder.hub.launch`)

- `format_outcome` for every `LaunchOutcomeKind` (`started`, `restarted`,
  `deleted`, `would_delete`, `removed_missing`, `skipped`) with an issue number,
  `issue=None` (no `#`), and an empty reason (no `: `).
- `emit`:
  - every non-`skipped` outcome logs exactly one INFO line, also when repeated in
    the next call;
  - a `skipped` outcome logs in the first call and not in a second identical call;
  - it logs again when its reason changes;
  - a capacity outcome (`issue=None`) whose counts change (`at capacity (3/3)` →
    `at capacity (4/4)`) does not re-log;
  - a `skipped` outcome that disappears and comes back is logged again.
- Two fresh `LaunchLog` instances do not share memory.
