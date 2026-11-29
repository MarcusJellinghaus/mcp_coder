# Step 11: Review lanes — round-labelled lines

## LLM prompt

Read `pr_info/steps/summary.md` (sections "Start lines are the stage index" and
"One source per label"), then implement `pr_info/steps/step_11.md`. Tests first
(`tests/workflows/review/test_output_lines.py`), then the code. Watch
`review/core.py` (712 lines; limit 750). Run the checks listed in the summary;
one commit.

## WHERE

- `src/mcp_coder/workflows/review/core.py`
- `src/mcp_coder/workflows/review/steps.py` (`_after_steps`)
- `src/mcp_coder/workflows/review/severity.py` (`_apply_severity_floor`)
- New test: `tests/workflows/review/test_output_lines.py`

## WHAT

```python
def _after_steps(
    config: ReviewConfig, project_dir: Path, provider: str,
    mcp_config: str | None, settings_file: str | None,
    is_dismiss: bool, round_label: str,
) -> tuple[str | None, RebaseOutcome | None, str | None]: ...

def _apply_severity_floor(
    verdict: Verdict, report: str, round_number: int, config: ReviewConfig,
    pending_ci_note: str | None, round_label: str,
) -> Verdict: ...
```

## HOW

In the round loop of `run_review_workflow`, compute once per round
`round_label = config.round_label(run_number, round_number)` and use it for the
fix commit's `label=` too. All new lines at OUTPUT (`from mcp_coder.utils.log_utils import OUTPUT`):

| Replaces (INFO) | New OUTPUT line |
|---|---|
| `%s round %d/%d: reviewer starting` | `%s: reviewer starting`, round_label |
| `Round %d: supervisor triage starting` | `%s: supervisor triage`, round_label |
| `Round %d: verdict '%s'` | `%s verdict: '%s'`, round_label, decision |
| `Round %d: applying %d fix task(s)` | `%s: applying fixes`, round_label |

- `severity.py`: `Round %d: severity floor: downgrading tasks -> dismiss (max=%s)`
  (INFO) → OUTPUT `"%s severity floor: downgrading tasks -> dismiss (max=%s)", round_label, top`.
  Both callers/tests pass `round_label`.
- `steps._after_steps`, after the `if not config.run_after_steps` return:
  - `logger.log(OUTPUT, "%s: rebase", round_label)` before `rebase_with_llm_fallback`;
  - `logger.log(OUTPUT, "%s: CI check", round_label)` right before `check_and_fix_ci`
    (after the `if not branch` return);
  - `CI is red mid-loop; carrying it forward as a review finding` → OUTPUT.
  - Document `round_label` in the docstring.
- Both `_after_steps` calls in `core.py` pass `round_label=round_label`.
- Other `Round %d: …` WARNING/ERROR lines stay as they are.
- If `check_file_size` reports `review/core.py` over 750 lines, move `_CI_NOTE`
  and `EMPTY_REPORT_RETRIES` into `review/steps.py` with
  `mcp__mcp-tools-py__move_symbol` and update the importers; no allowlist entry.

## ALGORITHM

```
for round_number in 1..MAX:
    round_label = config.round_label(run_number, round_number)
    log OUTPUT "{round_label}: reviewer starting" ... "{round_label}: supervisor triage"
    verdict = _apply_severity_floor(..., round_label)
    log OUTPUT "{round_label} verdict: '{decision}'"
    dismiss -> _after_steps(..., round_label=round_label); tasks -> "applying fixes", commit, _after_steps(...)
```

## DATA

Return values unchanged.

## Tests (`tests/workflows/review/test_output_lines.py`)

Reuse the review-core mocks of the existing tests in `tests/workflows/review/`.

- Run 1, plan lane, one `dismiss` round → OUTPUT `Plan review round 1: reviewer starting`,
  `Plan review round 1: supervisor triage`, `Plan review round 1 verdict: 'dismiss'`;
  no `rebase` / `CI check` lines (plan lane has no after-steps).
- Implementation lane, run 2 (`next_run_number` → 2), round 1 `tasks` then
  round 2 `dismiss` → lines carry `Code review 2 round 1` / `… round 2`, including
  `Code review 2 round 1: applying fixes`, `…: rebase`, `…: CI check`.
- Start lines match `SECTION_PATTERN`; the verdict line does not.
- `_apply_severity_floor` downgrade → OUTPUT
  `Code review round 3 severity floor: downgrading tasks -> dismiss (max=low)`;
  does not match `SECTION_PATTERN`.
- `_after_steps` with CI red, `is_dismiss=False` → `CI is red mid-loop…` at OUTPUT.

Update existing tests calling `_after_steps` / `_apply_severity_floor` or
asserting the replaced `Round %d:` messages.
