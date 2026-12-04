# Step 4 — `workflow_utils`: the label-change log-line pattern

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`)
only. TDD: tests first, then code. Run the summary's checks, then commit.

## WHERE

- Modified: `src/mcp_coder/workflow_utils/label_transitions.py`, `tools/jenkins_watch_labels.py`
- Tests: extend `tests/workflow_utils/test_label_transitions.py` (the module that defines
  the pattern) and `tests/tools/test_jenkins_watch_labels.py`

## WHAT

```python
# label_transitions.py, module level
LABEL_CHANGE = re.compile(
    r"Successfully updated issue #\d+ label: (?P<change>.+)$"
    r"|Updated issue #\d+ to (?P<status>\S+)"
)
```

Comment above it: matches the line `update_workflow_label` logs on success and the line
`cli/commands/set_status.py` logs; `jenkins_watch` parses saved logs with it — change both
emitters and this pattern together. Add to `__all__` if the module has one.

## HOW

- `tools/jenkins_watch_labels.py`: delete its own `LABEL_CHANGE`; import it from
  `mcp_coder.workflow_utils.label_transitions`. In the `LOG_PATTERNS` `"decision"` regex,
  replace the two alternatives `Successfully updated issue #\d+ label:` and
  `Updated issue #\d+ to ` with `{LABEL_CHANGE.pattern}` (one alternative, inside the
  existing rf-string concatenation). Keep the order of `LOG_PATTERNS` and every other
  alternative unchanged.
- The emitters (`label_transitions.update_workflow_label`, `set_status.py`) are not changed.

## ALGORITHM

```
decision = re.compile(
    r"Blocked marker found:|REVIEW HANDED OFF| - Reason: "
    rf"|^{_TS}WARNING: Reason: |{LABEL_CHANGE.pattern}"
    rf"|Skipped set-status|Workflow failed|^{_TS}Finished: "
)
```

## DATA

`LABEL_CHANGE.search("... Successfully updated issue #43 label: status-06:implementing → status-07:code-review")["change"]
== "status-06:implementing → status-07:code-review"`;
`LABEL_CHANGE.search("Updated issue #43 to status-10:pr-created")["status"] == "status-10:pr-created"`.

## Tests (first)

`tests/workflow_utils/test_label_transitions.py` (add a `LABEL_CHANGE` test class; no new
test file):
- build sample lines with the emitters' format strings
  (`"Successfully updated issue #%s label: %s → %s" % (43, "a", "b")`,
  `"Updated issue #%s to %s" % (43, "status-10:pr-created")`), with and without a
  `2026-11-26 18:04:00 - OUTPUT - ` style prefix → groups as in DATA;
- unrelated lines (`"Skipped set-status"`) don't match.

`tests/tools/test_jenkins_watch_labels.py` (new `scan_log` test): the `decision` regex
now needs text after `label: ` and a non-space token after `to `, so check that both
emitter lines are still classified as `decision`. Build each line from the emitter's
format string exactly as written today — `"Successfully updated issue #%s label: %s → %s"`
(`label_transitions.update_workflow_label`) and `"Updated issue #%s to %s"`
(`cli/commands/set_status.py`) — with a `2026-11-26 18:04:00 - OUTPUT - ` prefix, and
assert `[m.kind for m in labels.scan_log(line)] == ["decision"]` for each.

The existing watcher tests (`scan_log` / `label_change`) must pass unchanged.

## Commit

`refactor(workflow_utils): share the label-change log pattern with the watcher`
