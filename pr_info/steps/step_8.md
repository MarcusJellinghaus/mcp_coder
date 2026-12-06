# Step 8 — Real-data probe, marker lists, docs

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_8.md`), plus issue #1569's "Real-data probe" bullet, the Constraints "Probe via MCP" and "Docs follow in the same PR", and the acceptance criterion on the probe. Steps 1–7 are merged. Implement step 8 only: the probe test, the marker registration and exclusions, and the doc updates. Verify the probe skips without `MCP_CODER_HUB_PROBE=1`, also under `-m hub_probe_integration`. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## WHERE

- New: `tests/hub/test_real_data_probe.py`
- Modify: `pyproject.toml`, `.claude/CLAUDE.md`, `.github/workflows/ci.yml`, `.run/pytest in tests - just unit tests.run.xml`, `tools/get_pytest_performance_stats.bat`, `tools/ci_coverage_summary.py` (and its test, if one pins `MARKER_TRAP_CAVEAT`)
- Modify: `docs/hub/data-model.md`, `docs/hub/architecture.md`

## WHAT

### `tests/hub/test_real_data_probe.py`

```python
pytestmark = pytest.mark.hub_probe_integration
PROBE_ENV = "MCP_CODER_HUB_PROBE"
WAIT_SECONDS = 600                      # below the 900 s run_pytest_check timeout

def test_real_data_probe(tmp_path: Path) -> None
def _is_target(snapshot: HubSnapshot, issue_cache_ok_at: datetime | None) -> bool
def _print_snapshot(snapshot: HubSnapshot) -> None
```

### Marker registration and exclusion

- `pyproject.toml` `markers`: `"hub_probe_integration: real-data hub probe over the user's config.toml, sessions file and issue cache (opt-in; also needs MCP_CODER_HUB_PROBE=1)"`, plus a usage comment line `# -m "hub_probe_integration"  (with MCP_CODER_HUB_PROBE=1)`.
- Append ` and not hub_probe_integration` to the `-m` expression in: the fast-run command of `.claude/CLAUDE.md`, `.github/workflows/ci.yml` (unit-test step), `.run/pytest in tests - just unit tests.run.xml`, `tools/get_pytest_performance_stats.bat`.
- `.claude/CLAUDE.md` Markers line: add `` `hub_probe_integration` ``.
- `tools/ci_coverage_summary.py` `MARKER_TRAP_CAVEAT`: add `` `hub_probe_integration` `` to the listed markers.

## HOW

- Imports from `mcp_coder.hub.core`: `build_engine` (`app`), `HubOptions`, `default_settings_path`, `STATUS_ROWS` (`publish`); `get_config_file_path`, `get_config_values` (`mcp_coder.utils.user_config`); `load_vscodeclaude_config` (`mcp_coder.workflows.vscodeclaude.config`). No imports from other test packages.
- `build_engine(HubOptions(no_launch=True), on_snapshot, settings_path=tmp_path / "hub.json")` — the user's `hub.json` is never written; no single-instance lock (H1b adds it as opt-in). Like `vscodeclaude status`, the run writes the shared issue cache.
- Run for real (manual, needs the user's data):
  `run_pytest_check(markers=["hub_probe_integration"], env_vars={"MCP_CODER_HUB_PROBE": "1"}, extra_args=["-n", "0", "-s"], timeout_seconds=900)`.

## ALGORITHM

```
skip unless os.environ.get(PROBE_ENV) == "1"; skip without config.toml, without workspace_base (load_vscodeclaude_config ValueError), without a GitHub token
user_hub = default_settings_path(); before = user_hub.stat() if it exists
on_snapshot: append to a list under a Condition and notify; engine.start(); wait ≤ WAIT_SECONDS for the target; finally engine.stop()
target = first snapshot where sessions.last_ok ≥ sessions.last_started ≥ t0, t0 = issue_cache.last_ok of the first snapshot that has it   (the after= run)
print one line per row (#n, repo, status, next action, selected_by) + indented why lines, then footer items, then sessions run time (last_ok − last_started)
assert target found; no SourceState.last_error; user hub.json unchanged (same existence, mtime, size)
raw = global_facts[STATUS_ROWS].value; canon = {k[0].casefold(): k[0] for k in snapshot.issues}
key = (canon.get(repo.casefold()), number); a raw row whose repo has no cached issue (canon miss → None) is skipped, never a KeyError
rows_by_key = {r.key: r for r in snapshot.rows}
expected = rows of raw whose key is in snapshot.issues (cached IssueData) and occurs once in raw
assert expected keys ⊆ rows_by_key
dup = {k for k in expected if rows_by_key[k].next_action == "duplicate sessions"}   # the hub's own rule: 2+ SESSIONS parts not in to_be_deleted;
                                                                                    # raw STATUS_ROWS drops closed-issue sessions with a missing folder, so a raw count can miss them
for each expected key not in dup: row.next_action == status_row.action             # duplicate keys printed, not compared
```

## DATA

Printed lines, e.g. `#1569  mcp_coder  04:plan-review  | -> Restart  | active`, why lines indented by four spaces.

## Docs (`docs/hub/data-model.md`, `docs/hub/architecture.md`)

Apply every item of the issue's Constraints "Docs follow in the same PR" list (data-model §1, §2, §3 incl. `AssessContext` fields, `RowMemory.status_first_seen_at` pair, `busy` clearing, catalogue load and pre-assess pass in the pipeline, cost rule, layer 1b, `LinkIndex` field types, `PartKey.name` note, `RowFacts.parts` not a storage field, `PINNED` → F11; §4.1 `executor_job_path` optional and `RepoState` error; §4.3 catalogue per publish and `jenkins_operations/console_log.py::status_labels`; §4.8 launch preview from G2's preview functions and launch outcomes via `run_launch_cycle(..., outcomes=...)`; §4.10 no `PINNED` cell, `held: <reason>`; §4.11 `global_facts`, `cycles`, `SourceState.last_started`, notifications → F11; §4.12 filter defaults, `column_filters` → F8; architecture §3 grouping hook / notifications / column filter values, §4 cost by scope and the pools), plus the additions of this PR:
- §4.11: `HubSnapshot.paused_until`, `HubSnapshot.config_error`; `SourceState.last_error` = the latest run's error.
- §3: `SESSIONS_SUMMARY` global fact of the `sessions` source; `STATUS_ROWS` derived by the engine; row facts stored under the source name, global parts under their own names; `SourceResult.repo_errors` / `repo_fetched` semantics.
- §3 view modes: the `active` selector also picks every `status_rows` key with cached `IssueData`.
- architecture §4 Threads: `DaemonWorkers` (sources 4, one per cycle, actions 2, publish 1), `tick()` scheduler, daemon threads so a hung worker never blocks exit.

## Tests

- `test_real_data_probe.py` as above. Check with `run_pytest_check(markers=["hub_probe_integration"], extra_args=["-n", "0"])` without the env var: the test is reported as skipped.
- The fast unit run still deselects nothing new except the probe.
