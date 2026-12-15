# Step 8 — Jenkins cell tooltip `log:` line, and docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 8** as described in
`pr_info/steps/step_8.md`. Steps 1–7 are done. Write the tests first, then the code,
then update the four docs files. Only touch the files listed under WHERE. One commit
for this step.

## WHERE

- `src/mcp_coder/hub/core/columns/jenkins.py`
- `tests/hub/core/columns/test_jenkins.py`
- `docs/hub/data-model.md`
- `docs/hub/data-inventory/jenkins.md`
- `docs/hub/data-inventory/hub-memory-and-settings.md`
- `docs/hub/architecture.md`

## WHAT

```python
MAX_TOOLTIP_LOG_WIDTH = 150

def _log_line(excerpt: LogExcerpt) -> str | None:
    """Return ``log: <line> (+N more)`` for the tooltip; ``None`` without a line."""
```

`jenkins_tooltip` appends `_log_line(cell.excerpt)` when the cell has an excerpt and
the result is not `None`; docstring mentions the line.

## HOW

- Imports from `mcp_coder.jenkins_operations.console_log`: `LogExcerpt`,
  `TRACEBACK_HEADER`, `strip_timestamp` (allowed; never `jenkins_tools`).
- Candidates: matches whose `strip_timestamp(text).strip() != TRACEBACK_HEADER`.
- Pick the first `error` candidate, else the first candidate; none → `None`.
- Text: `strip_timestamp(text).strip()`, cut to `MAX_TOOLTIP_LOG_WIDTH` with `…`
  appended when cut. A multi-line `ERROR:` message shows its first line (the
  continuations are separate matches and appear in Details…).
- `(+N more)` with `N = excerpt.total - 1`, omitted when `N == 0`.
- Text is already scrubbed by the source (step 5).

## ALGORITHM

```
candidates = [m for m in excerpt.matches if strip_timestamp(m.text).strip() != TRACEBACK_HEADER]
if not candidates: return None
pick = next((m for m in candidates if m.kind == "error"), candidates[0])
text = strip_timestamp(pick.text).strip(); cut to 150 + "…" if longer
more = excerpt.total - 1
return f"log: {text}" + (f" (+{more} more)" if more else "")
```

## DATA

Tooltip ends e.g. with `log: ValueError: no plan file found (+3 more)`.

## Tests (write first, in `tests/hub/core/columns/test_jenkins.py`)

- A warning before an error → the error line is shown.
- Traceback header + exception line → the exception line is shown, not the header.
- Timestamper prefix (`[10:00:00] `) is stripped.
- A 300-character line → 150 characters plus `…`.
- `total` 4 → `(+3 more)`; `total` 1 → no suffix.
- Excerpt with no matches, or cell without excerpt → tooltip unchanged from today.

## Docs

- `docs/hub/data-model.md`:
  - class diagram `Build { BuildInfo; label; log_label; excerpt }`;
  - `FINISHED_BUILDS` row: entries carry `log_label` and, for `failure` /
    `unstable` / `aborted`, the scrubbed `excerpt`;
  - `RowMemory` table: new `build_excerpt` row — `BuildExcerpt(build: BuildKey,
    excerpt: LogExcerpt) | None`; set by the Jenkins source's `excerpt_update` when a
    problem build of the issue finishes; never cleared; read by `jenkins_cell`
    (only for the build it shows);
  - §4.7 `log_label` row: computed with the excerpt by `read_log` (one scan);
  - cells row / §4.7: `JENKINS_CELL` carries `excerpt`, shown in Details… and the
    tooltip `log:` line.
- `docs/hub/data-inventory/jenkins.md`:
  - `log_matches` row: `scan_log` / `LOG_PATTERNS` / `MAX_PRINTED_MATCHES` now in
    `jenkins_operations/console_log.py`; traceback exception lines and `ERROR:`
    continuations are `error`; hub use: Details… section and tooltip `log:` line
    for problem builds (replace "hub use not planned");
  - `build_status` row: `PROBLEM_STATUSES` now in `jenkins_operations/builds.py`.
- `docs/hub/data-inventory/hub-memory-and-settings.md`: new `RowMemory.build_excerpt`
  row in the per-field table (after `RowMemory.last_build`, same columns):
  matched log lines of the issue's last problem build (`failure` / `unstable` /
  `aborted`); `BuildExcerpt \| None`; Jenkins source (`excerpt_update`, from
  `FinishedBuild.excerpt`); memory; set when a problem build finishes, never
  cleared; read by `jenkins_cell` only for the build it shows; Details… section and
  tooltip `log:` line; lost on restart.
- `docs/hub/architecture.md` (line 74, the `RowMemory` list in **Layers**): add
  "the last problem build's log excerpt" after "last build".
