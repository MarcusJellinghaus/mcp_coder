# Step 5 — Jenkins cell, `DARK_RED` attention, Details section

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only. Write the tests first, then the code. One commit: tests, implementation and docs of this step.

## WHERE

- `src/mcp_coder/hub/core/assess/jenkins_cell.py`
- `src/mcp_coder/hub/core/diagnostics.py` (`row_details_text`)
- Tests: `tests/hub/core/assess/test_jenkins_cell.py`, `tests/hub/core/test_diagnostics.py`
- Docs: `docs/hub/data-model.md` (§4.7 table: the quiet-build attention row next to `mismatch`, and Details…)

## WHAT

```python
# JenkinsCell: new last field
    log_tail: LogTail | None = None
    """Log tail of the issue's running build (``JenkinsPart.log_tail``); carries its own number."""

QUIET_TEXT = "no log output for {minutes} min (#{number})"
```

## HOW

- `JenkinsCellContributor.contribute`: take `log_tail` from the `JENKINS` part (`None` without a part) and pass it to `JenkinsCell`. When `log_tail.quiet_since` is set, `draft.raise_attention(Attention.DARK_RED, QUIET_TEXT.format(...))` with minutes from `ctx.now`. Update the module docstring.
- `row_details_text`: after the existing sections, when the row's `JENKINS_CELL` has a `log_tail` with `quiet_since`, append the tail section. Lines pass through `scrub_text` (same module). Add the import of `JENKINS_CELL` from `.assess.jenkins_cell` (`diagnostics.py` does not import it today).

## ALGORITHM

```
contribute: ... (existing cell logic)
    tail = part.log_tail if part is not None else None
    set_cell(JenkinsCell(..., log_tail=tail))
    if tail is not None and tail.quiet_since is not None:
        minutes = int((ctx.now - tail.quiet_since).total_seconds() // 60)
        draft.raise_attention(DARK_RED, QUIET_TEXT.format(minutes=minutes, number=tail.number))

row_details_text: ...
    tail = cell.log_tail if cell else None
    if tail and tail.quiet_since:
        lines.append(f"Jenkins log tail (#{tail.number}, no log output since {tail.quiet_since.astimezone():%H:%M}):")
        lines += [f"  {scrub_text(line)}" for line in tail.lines]
```

## DATA

- `JenkinsCell.log_tail: LogTail | None` — the typed value `mcp-coder watch` (#1876) reads.
- Attention reason text: `no log output for N min (#<build>)`.

## Tests

- Contributor: part with a quiet tail → cell carries it, attention `DARK_RED` with the exact text; tail without `quiet_since` → cell carries it, no attention raised; no part (memory fallback) → `log_tail` `None`.
- `row_details_text`: quiet tail → header line (expected time built with the same `astimezone()` format) and indented lines; a line holding a token (e.g. `token=abc123`) is redacted; tail not quiet or no Jenkins cell → no section (existing expectations unchanged).
