# Step 7 — `EpicWatch` wiring: run set, `run.toml`, decision events, `status.md`, done

## LLM prompt

> Read `pr_info/steps/summary.md` (design points 5–9) and this file (`pr_info/steps/step_7.md`);
> the exact lines are in `docs/hub/watch-contract.md` (section "Epic (epic)", WX-45, WX-46). Write
> the scenario tests first, then wire `run_state.py` and `epic_run.py` into
> `src/mcp_coder/hub/core/watch/epic_watch.py`, add `write_status`, and remove the `--issues`
> extras, `--since` and `--watch-only` paths from `EpicWatch`. Update the existing epic scenario
> tests to the new exact output and, where they differ, the contract's WC rows. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/run_state.py` — add `write_status`.
- `src/mcp_coder/hub/core/watch/epic_watch.py` — `__init__`, `_prepare`, `_open`, `_results`,
  new `_decision_events`, new `_write_status`; module docstring.
- `src/mcp_coder/hub/core/watch/epic.py` — module docstring (candidates now come from the run set).
- Tests: new `tests/hub/core/watch/test_scenarios_epic_run.py`; update
  `test_scenarios_epic.py`, `test_scenarios_epic_end.py`; helpers in `epic_helpers.py` /
  `harness.py`; `write_status` cases in `test_run_state.py`.
- Docs: `docs/hub/watch-contract.md` epic rows only where the exact output differs from step 1.

## WHAT

```python
# run_state.py
def write_status(path: Path, text: str) -> bool:
    """Replace ``path`` with ``text`` via ``<name>.tmp`` + ``os.replace``; ``False`` on ``OSError``."""

# epic_watch.py (EpicWatch)
self._reader = RunConfigReader(options.log_dir / "run.toml", epic[0])
self._run: RunSet                        # last computed run set
self._sent: dict[IssueKey, tuple[object, ...] | None] = {}
self._noted_keys: set[IssueKey] = set()  # not-offered notes printed
self._status_text: str | None = None     # last written status.md

def _decision_events(self, out: Out, snapshot: HubSnapshot) -> Plan: ...
def _write_status(self, plan: Plan) -> None: ...
```

## HOW

- `_prepare(out, snapshot)`:
  1. `note = self._reader.read()` → `out.say(note)` when set;
  2. `self._run = run_set(epic, snapshot.issues, snapshot.links, config.added, registry, labels)`;
  3. `found = self._run.members` replaces `candidates(...)`; scope =
     `{epic, *self._run.scope(registry)}` (outside blockers of configured repos join the scope);
  4. the existing join / keep / baseline logic stays, minus `self._extras` (all entries are
     candidates now; `_assign` sets `cache_checked` for all);
  5. print `note: <entry>: <reason>; watched, not offered` once per outside key with a reason and
     once per `unwatched_children` key (`self._noted_keys`).
- `_open`: drop the `--since` findings loop (epic mode has no `--since`); after the `watching`
  line and the entry events call `_decision_events`.
- `_results`: after `_entry_events` and the joins, call `_decision_events`; the done check uses
  `epic_done(snapshot, epic, plan.done_keys, labels, read)` (closed epic still ends the run).
- `_decision_events`: build `prs` from `snapshot.rows` (`PR_CELL`), `plan(...)`, then the
  last-state dedupe below; then `_write_status(plan)`.
- Decision entries use `self._entry(key)` naming (`entry_name`); `nothing-left` uses
  `Entry(",".join(members), epic)` with detail `(outside: …)` when any; all through
  `self._event(...)` (→ `event_text` + `; listed`, i.e. `stamped`).
- `_write_status`: `text = status_markdown(entry_name(epic, epic), config.merge, plan.rows)`;
  write when `text != self._status_text` and `write_status(...)` succeeded → store text
  (failed replace → retried next step).
- No `--issues` entries in epic mode: `options.entries` is ignored by `EpicWatch`
  (`WatchOptions.entries` docstring "epic: none" from step 3).

## ALGORITHM

```
_decision_events(out, snapshot):
    p = plan(epic, issues, links, prs, self._run, self._reader.config, labels)
    current = {d.key: d for d in p.decisions}
    if p.waiting: current[epic] = Decision("nothing-left", epic, detail, ("nothing-left", *waiting))
    for d in [*p.decisions, current.get(epic)] if present: if self._sent.get(d.key) != d.state: print event; self._sent[d.key] = d.state
    for key in self._sent: if key not in current: self._sent[key] = None   # held / moved on → re-fires later
    self._write_status(p); return p
```

## Tests (write first)

Helpers (`epic_helpers.py` / `harness.py`): `set_epic(..., body=...)`; `IssueCache.set_issue(...,
blocked_by=[(repo, n, state)])` writing `blocked_by` refs (and `blocked_by_open`);
`write_run_toml(harness, text)` writing `options.log_dir / "run.toml"` (bump mtime).

New `test_scenarios_epic_run.py` (one test per acceptance line):
- status-01 member → one `EVENT: analyse 43`; stays at status-01 for 30 min → no second;
- restart (new harness, same state) → the event again;
- held in `run.toml` → no `analyse`; release (file rewritten) → `analyse` again;
- status-01b without open blocker → `final-round`; with every open blocker at status-99 →
  `close-blocker`;
- status-10 with PR #7 → `merge 43 PR #7 ready`; readiness change only → no new event;
- other-repo child under `## Children in other repos` (`owner/repo#12`) is watched (label line,
  `EVENT: problem owner/repo#12` on a failing build) without `--issues`; a ref under `## Related`
  prints nothing;
- new outside blocker added mid-run → exactly one `EVENT: outside-blocker owner/repo#9 (blocks 43)`
  without restart; `declined` → none, `status.md` row note `declined`;
- `added` blocker gets decision events; after its blocker link is removed it stays (row in
  `status.md`, events continue);
- outside blocker with the `Epic` label → one `note: …; watched, not offered`, no event;
- only human labels left → one `EVENT: nothing-left 43,44`;
- every unheld member finished while one is held → `RESULT: done 40`, exit 0;
- `status.md` exists in the run folder after the first poll and matches labels / `run.toml`
  (held note) after a change; unchanged state → file not rewritten (mtime unchanged);
- half-written `run.toml` → one `note: run.toml: …; keeping the last good values`, held set kept.

`test_run_state.py`: `write_status` writes the text, leaves no `.tmp`, returns `False` when the
target is a directory.

Existing tests: update exact outputs (e.g. WC-71, WC-79, WC-82, WC-84 gain `nothing-left` /
`merge` lines); delete WC-78 (`--since`) and WC-80 (`--watch-only`) tests; rewrite
`test_wc86_issues_add_entries_that_are_no_sub_issue` and WC-99 with `added` in `run.toml`. Keep
`test_follower_regexes_match_the_watch_lines` and WC-84 passing.

## DATA

`EVENT:` lines per the contract; `status.md` text from `status_markdown`; `_sent` maps a key to
the last decision state printed (`None` = none pending).
