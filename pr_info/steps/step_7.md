# Step 7 — `EpicWatch` wiring: run set, scope, `run.toml`, done rule

## LLM prompt

> Read `pr_info/steps/summary.md` (design points 5, 7 and 8) and this file
> (`pr_info/steps/step_7.md`); the rules are in `docs/hub/watch-contract.md` (section "Epic (epic)",
> WX-45, section "Run folder"). Write the tests first, then wire `RunConfigReader` (`run_state.py`)
> and `run_set` (`epic_run.py`) into `src/mcp_coder/hub/core/watch/epic_watch.py`, remove the
> `--issues` extras, `--since` and `--watch-only` paths from `EpicWatch`, and end the run on the
> unheld members. No decision events and no `status.md` yet (step 8). Update the existing epic
> scenario tests this changes and, where they differ, the contract's WC rows. One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/epic_watch.py` — `__init__`, `_prepare`, `_assign`, `_open`,
  `_results`; module docstring.
- `src/mcp_coder/hub/core/watch/epic.py` — module docstring (candidates now come from the run set).
- Tests: `test_scenarios_epic.py`, `test_scenarios_epic_end.py`; helpers in `epic_helpers.py` /
  `harness.py`.
- Docs: `docs/hub/watch-contract.md` epic rows only where the exact output differs from step 1.

## WHAT

```python
# epic_watch.py (EpicWatch)
self._reader = RunConfigReader(options.log_dir / "run.toml", epic[0])
self._run: RunSet = RunSet((), (), ())   # last computed run set
self._noted_keys: set[IssueKey] = set()  # not-offered notes printed
```

## HOW

- `_prepare(out, snapshot)`:
  1. `note = self._reader.read()` → `out.say(note)` when set;
  2. `self._run = run_set(epic, snapshot.issues, snapshot.links, config.added, registry, labels)`;
  3. `found = self._run.members` replaces `candidates(...)`; scope =
     `{epic, *self._run.scope(registry)}` (outside blockers of configured repos join the scope,
     so their labels and parent get cached);
  4. the existing join / keep / baseline logic stays, minus `self._extras` (all entries are
     run-set members now; `_assign` sets `cache_checked` for all);
  5. print `note: <entry>: <reason>; watched, not offered` once per outside key with
     `known` and a reason, and once per `unwatched_children` key (`self._noted_keys`).
- `_open`: drop the `--since` findings loop (epic mode has no `--since`).
- `_results`: the done check uses
  `epic_done(snapshot, epic, [k for k in self._run.members if k not in config.held], labels, read)`
  (closed epic still ends the run; held members don't keep it open).
- No `--issues` entries in epic mode: `options.entries` is ignored by `EpicWatch`
  (`WatchOptions.entries` docstring "epic: none" from step 3).

## Tests (write first)

Helpers (`epic_helpers.py` / `harness.py`): `set_epic(..., body=...)`; `IssueCache.set_issue(...,
blocked_by=[(repo, n, state)])` writing `blocked_by` refs (and `blocked_by_open`);
`write_run_toml(harness, text)` writing `options.log_dir / "run.toml"` (bump mtime).

New scenarios in `test_scenarios_epic.py` / `test_scenarios_epic_end.py`:
- other-repo child under `## Children in other repos` (`owner/repo#12`) is watched (label line,
  `EVENT: problem owner/repo#12` on a failing build) without `--issues`; a ref under `## Related`
  prints nothing;
- `added` issue in `run.toml` is watched like a sub-issue; after its blocker link is removed it
  stays watched;
- outside blocker of a member in a configured repo joins `harness.key_sets` (scope) without restart;
- outside blocker with the `Epic` label → one `note: …; watched, not offered` once it is cached;
- every unheld member finished while one is held → `RESULT: done 40`, exit 0;
- half-written `run.toml` → one `note: run.toml: …; keeping the last good values`, held set kept
  (checked through the done rule).

Existing tests: delete WC-78 (`--since`) and WC-80 (`--watch-only`) tests; rewrite
`test_wc86_issues_add_entries_that_are_no_sub_issue` and WC-99 with `added` in `run.toml`. Keep
`test_follower_regexes_match_the_watch_lines` and WC-84 passing.

## DATA

`RunSet` held on the watch; the not-offered notes are plain `note:` lines through `out.say`.
