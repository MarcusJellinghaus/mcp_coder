# Step 2 — Label lines: no `A → A`, GitHub-read duplicate suppressed

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` with TDD: first write/adjust the tests, see them fail, then change the code. Contract rows: WX-42, WC-97 and the WC rows whose GitHub-read duplicate was dropped in step 1. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/state.py` — `EntryState`
- `src/mcp_coder/hub/core/watch/step.py` — `Watch._finished`, `Watch._label_line`
- Tests: `tests/hub/core/watch/test_scenarios_issue.py`, `test_scenarios_issues.py`, `test_scenarios_epic.py`, `test_scenarios_all.py`

## WHAT

`EntryState` gains:

```python
logged: str | None = None
"""Label the last log-scan ``  label:`` line announced; cleared by the next label change read."""
```

No new functions.

## HOW / ALGORITHM

`_finished` (per newly finished build with `log_label`):

```
before = self._label_before(snapshot, key)
if before == (log_label,): label_line = None          # no A → A
else: label_line = f"  label: {from} → {log_label}"
      if (es := state.entries.get(key)) is not None: es.logged = log_label
```

`_label_line`, after the existing `if status == es.printed: return`:

```
es.printed = status; es.first_seen = out.now; state.idle_anchor = out.now
logged, es.logged = es.logged, None
if status != (logged,): out.say(prefix + label_text(status))
if follow_up(status, labels): out.say(prefix + "PR created")
```

Applies in every mode (shared code, no mode branch).

## Tests (write first)

- Update expectations that today show `  label: A → B` followed by the GitHub-read `label: B`: drop the GitHub-read line. Known: `test_wc71_log_label_then_read_gives_an_event` (epic), the issue-mode test around `f"  label: {IMPL} → {REVIEW}"`, the `PR_CREATING → PR_CREATED` test (keep its `PR created` line), the issues-mode `PLANNING → PLAN_REVIEW` test. Run the watch tests to find any others.
- New `test_wc97_no_label_line_when_the_log_repeats_the_label` (issue mode): read shows `REVIEW` while build #7 runs; #7 finishes `success` with log label `REVIEW` → no line starting with `  label: `.
- A test that a later change back to the logged label after another label still prints (e.g. log → B suppressed read; read C prints; read B prints) — only if cheap with the harness; otherwise skip.

## DATA

`EntryState.logged: str | None`. Output lines only change as described.
