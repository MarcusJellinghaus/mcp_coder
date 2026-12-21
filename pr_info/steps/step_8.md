# Step 8 — `EpicWatch` wiring: decision events, dedupe, `status.md`

## LLM prompt

> Read `pr_info/steps/summary.md` (design points 5, 6 and 9) and this file
> (`pr_info/steps/step_8.md`); the exact lines are in `docs/hub/watch-contract.md` (section
> "Epic (epic)", WX-46, section "Run folder"). Write the scenario tests first, then add
> `write_status` to `run_state.py`, wire `plan` / `status_markdown` (`epic_run.py`) into
> `src/mcp_coder/hub/core/watch/epic_watch.py` and add the `_before_start` hook to `step.py`.
> Update the existing epic scenario tests whose exact output gains decision lines and, where
> they differ, the contract's WC rows. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/run_state.py` — add `write_status`.
- `src/mcp_coder/hub/core/watch/step.py` — `Watch.step`: before the start, return
  `self._before_start(out, snapshot)` instead of `out.done()`; new `_before_start` (default:
  `out.done()`, so modes `issue`, `issues`, `all` are unchanged).
- `src/mcp_coder/hub/core/watch/epic_watch.py` — `__init__`, `_results`, new `_before_start`,
  new `_decision_events`, new `_write_status`; module docstring.
- Tests: new `tests/hub/core/watch/test_scenarios_epic_run.py`; update
  `test_scenarios_epic.py`, `test_scenarios_epic_end.py`; `write_status` cases in
  `test_run_state.py`.
- Docs: `docs/hub/watch-contract.md` — decision-event and `status.md` rows where the exact output
  differs from step 1; WC rows for the new scenarios.

## WHAT

```python
# run_state.py
def write_status(path: Path, text: str) -> bool:
    """Replace ``path`` with ``text`` via ``<name>.tmp`` + ``os.replace``; ``False`` on ``OSError``."""

# step.py (Watch)
def _before_start(self, out: Out, snapshot: HubSnapshot) -> StepOutput:
    """Return the output of a step before the start gate opened; nothing more by default."""

# epic_watch.py (EpicWatch)
self._sent: dict[IssueKey, tuple[object, ...] | None] = {}
self._status_text: str | None = None     # last written status.md

def _before_start(self, out: Out, snapshot: HubSnapshot) -> StepOutput: ...
def _decision_events(self, out: Out, snapshot: HubSnapshot) -> None: ...
def _write_status(self, plan: Plan) -> None: ...
```

## HOW

- Decisions and `status.md` need GitHub data only, never Jenkins:
  - `_before_start`: when `self._gate_ready(snapshot)` (scope unchanged and every watched repo
    read — the GitHub half of the start gate; Jenkins is checked separately in `Watch.step`),
    call `_decision_events`; return `out.done()`. A Jenkins outage at start therefore still
    gives decision events and `status.md`.
  - `_results`: after `_entry_events` and the joins, call `_decision_events` — its only call
    after the start. `_open` does not call it (it ends in `_results`), so the opening step
    runs it once. Events already sent before the start are not repeated (`_sent`).
- `_decision_events`: build `prs` from `snapshot.rows` (`row.cells.get(PR_CELL)`), `plan(...)`,
  then the last-state dedupe below; then `_write_status(plan)`.
- Decision entries use `self._entry(key)` naming (`entry_name`); `nothing-left` uses
  `Entry(",".join(members), epic)` with detail `(outside: …)` when any; all through
  `self._event(...)` (→ `event_text` + `; listed` when a listing exists, i.e. `stamped`).
- `_write_status`: `text = status_markdown(entry_name(epic, epic), config.merge, plan.rows)`;
  write `options.log_dir / "status.md"` when `text != self._status_text` and `write_status(...)`
  succeeded → store text (failed replace → retried next step).

## ALGORITHM

```
_decision_events(out, snapshot):
    p = plan(epic, issues, links, prs, self._run, self._reader.config, labels)
    current = {d.key: d for d in p.decisions}
    if p.waiting: current[epic] = Decision("nothing-left", epic, detail, ("nothing-left", *waiting))
    for d in [*p.decisions, current.get(epic)] if present: if self._sent.get(d.key) != d.state: print event; self._sent[d.key] = d.state
    for key in self._sent: if key not in current: self._sent[key] = None   # held / moved on → re-fires later
    self._write_status(p)
```

## Tests (write first)

New `test_scenarios_epic_run.py` (one test per acceptance line):
- status-01 member → one `EVENT: analyse 43`; stays at status-01 for 30 min → no second;
- restart (new harness, same state) → the event again;
- held in `run.toml` → no `analyse`; release (file rewritten) → `analyse` again;
- status-01b without open blocker → `final-round`; with every open blocker at status-99 →
  `close-blocker`;
- status-10 with PR #7 → `merge 43 PR #7 ready`; readiness change only → no new event;
- new outside blocker added mid-run → exactly one `EVENT: outside-blocker owner/repo#9 (blocks 43)`
  without restart, printed only after `owner/repo#9` is cached (none on the steps before);
  `declined` → none, `status.md` row note `declined`;
- `added` blocker gets decision events; after its blocker link is removed they continue (row in
  `status.md`);
- only human labels left → one `EVENT: nothing-left 43,44`;
- Jenkins down at start (`jenkins.error = "down"` before `start()`): after the first GitHub read
  `status.md` exists in the run folder and `EVENT: analyse 43` prints, with no `watching` line;
  once Jenkins works again the gate opens (`watching`) and `analyse 43` does not print again;
- `status.md` exists in the run folder after the first poll and matches labels / `run.toml`
  (held note) after a change; unchanged state → file not rewritten (mtime unchanged).

`test_run_state.py`: `write_status` writes the text, leaves no `.tmp`, returns `False` when the
target is a directory.

Existing tests: update exact outputs that gain `nothing-left` / `merge` lines (e.g. WC-71, WC-79,
WC-82, WC-84). Keep `test_follower_regexes_match_the_watch_lines` (decision lines without the
`; listed` suffix before Jenkins was ever read included) and WC-84 passing. Modes `issue`,
`issues`, `all`: existing tests unchanged.

## DATA

`EVENT:` lines per the contract; `status.md` text from `status_markdown`; `_sent` maps a key to
the last decision state printed (`None` = none pending).
