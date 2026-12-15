# Step 11 — Epic mode (`--epic`)

## LLM prompt

> Read `pr_info/steps/summary.md` (epic membership is computed from each snapshot) and this file, `pr_info/steps/step_11.md`. Implement only this step, test first: write the scenario tests of the contract section "Epic (epic)" of `docs/hub/watch-contract.md`, then add `hub/core/watch/epic.py` and its use in `Watch`. Today's done rule is `src/mcp_coder/jenkins_tools/watch_epic.py`. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/epic.py` (new)
- `src/mcp_coder/hub/core/watch/step.py` (extend: mode epic)
- `tests/hub/core/watch/test_scenarios_epic.py` (new)

## WHAT

```python
# watch/epic.py
def candidates(snapshot: HubSnapshot, epic: IssueKey) -> tuple[IssueKey, ...]
    """The epic's sub-issues in configured repos: LinkIndex.epics[epic], else the
    sub-issue refs of snapshot.issues[epic] (a closed epic is not in LinkIndex)."""

def is_member(snapshot: HubSnapshot, key: IssueKey, labels: LabelCatalogue) -> bool
    """Open, and its one status label is bot_pickup / bot_busy or has bots_follow_up."""

def epic_done(snapshot: HubSnapshot, epic: IssueKey, keys: Sequence[IssueKey],
              labels: LabelCatalogue) -> bool
    """The epic is closed, or every candidate is closed, at a merged label, or gone from the cache."""

def entry_name(key: IssueKey, epic: IssueKey) -> str
    """'<n>' for a child in the epic's repo, else 'owner/repo#<n>'."""
```

## HOW

- Each step: `keys = {epic} | candidates(...) | --issues entries` — the epic's own key is in every key set (also before the first read, see step 6's `set_keys`), so `IssueCacheSource` fetches the epic even when closed (WC-81 `RESULT: done 40`) and its repo stays shown when no child is in it; the epic is never an entry. When the set changed, return it in `StepOutput.keys` (`run_watch` calls `scope.set_keys`; unknown keys of unconfigured repos are ignored, no exit 2).
- Entries = members plus the `--issues` extras; the only epic state is `reported: set[tuple[IssueKey, state]]` with `state = (status labels, newest build number and status)`. An entry whose current state was reported is not an entry; a changed state makes it one again (WC-79).
- Results become `EVENT: <name> <entry>[ <detail>]; listed HH:MM:SS` lines; the watch goes on. Only `RESULT: done <epic>` (exit 0) and `RESULT: jenkins-error` (exit 3) end it.
- Events of current entries come before joins of the same read; a child that is no longer a sub-issue leaves silently.
- A new failing build of an open candidate at a human label joins it with its `problem` (WC-72); builds that ended before the issue became a candidate give no event (`FINISHED_BUILDS` baseline).
- Label results wait for the child's build to end (WX-38): `EVENT: problem` first, then the label event.
- `--idle`: time at a pickup label before `EVENT: waiting <entry> <label> (<waiting text>)`, one per wait (WC-75, WC-76); no `idle` result. `--report`: `EVENT: heartbeat <entry>` once per interval, counted from the build's start (WC-74).
- `--since`: `look_back` of step 9 with `watched` = open candidates; findings give `EVENT: unresolved <child>` without joining it (WC-78). Exception to step 6's slot order: in epic mode with `--since`, the `unresolved` finding lines and the `EVENT: unresolved` lines print before the `watching …` line (WC-78: `label:` → `unresolved …` → `EVENT: unresolved …` → `watching 43; 2 builds known`).
- `--watch-only` follows step 6's `--watch-only` rule (epic part, as `jenkins_tools/watch.py` line 495 `label_only=start and options.watch_only`). The start read prints the members' `label:` lines before `watching …` but decides no event from them. The events (`EVENT: your-turn 43 … (Overview)`, `EVENT: your-turn 44 … (blocked by dependency)`) come only from the first issue read after start (WC-80). Without `--watch-only` they follow the start read at once.
- No sub-issues: `note: epic #N: no sub-issues found; watching on` once, plus `; the issue cache has no sub_issues / parent fields (mcp-workspace older than #453?)` when the epic's issue data lacks those fields; `watching none; 0 builds known` (WC-85).

## ALGORITHM

```
keys = candidates(snapshot, epic) ; out.keys = {epic} | keys | extras if changed
if epic_done(...): print events of the last entries, then RESULT done <epic>; exit 0
entries = [k for k in keys if is_member(k) and state(k) not in reported] + extras
for each entry: results = entry_results(entry) (same rules as modes issue / issues)
for each result: EVENT line; reported.add((key, state(key)))
```

## DATA

- `state(key)`: `(tuple of status labels, (newest build number, status) or None)` from the row and its `JENKINS_CELL`.

## Tests (write first)

`test_scenarios_epic.py`: every `StepOutput.keys` contains the epic key; WC-71 … WC-88, each asserting the normalised lines and, where the contract ends the watch, the exit code (WC-81, WC-82: exit 0; WC-83: exit 3); for rows without a `RESULT:` the test runs for the contract's time and asserts no exit code.
