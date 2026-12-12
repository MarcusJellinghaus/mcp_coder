# Summary — #1779: split `hub/core/engine.py` (720) and `test_engine_cycles.py` (697)

Part of epic #1629 (split files over 650 lines). This is a pure move: no behaviour change.

Rules: `.claude/knowledge_base/refactoring_principles.md`, `docs/processes-prompts/refactoring-guide.md`
and the issue's own list of allowed non-move edits. Line ranges below were checked on
2026-12-12 and match the issue; re-read the files before moving.

## Architectural / design changes

`HubEngine` (~603 lines of one class) becomes a three-level inheritance chain. This is
the base-class pattern of #1694 (`hub/ui/main_window.py` → `WindowChrome` / `WindowActions`):

```
EnginePublish            hub/core/engine_publish.py   (~205)  rate-limit pause + publish
  └─ EngineCommands      hub/core/engine_commands.py  (~125)  run_action + set_* setters
       └─ HubEngine      hub/core/engine.py           (~470)  __init__, properties, lifecycle,
                                                              scheduling, cycles, settings callback
```

- **State is set only in `HubEngine.__init__`.** The bases declare the fields their methods
  use as bare class-level annotations (no value, so no class attribute). No `__init__`
  line moves.
- **No stubs.** A base only calls methods it holds or inherits: `EnginePublish._publish`
  calls `_active_pause`, `_request_changed` and `_prune_local_favourites` (all in
  `EnginePublish`); `EngineCommands` only calls `self._publish` (inherited).
- **No import cycle.** `engine_publish.py` and `engine_commands.py` never import `.engine`.
  `engine.py` imports `EngineCommands`; `engine_commands.py` imports `EnginePublish`.
- **Logger name.** The moved publish code logs on `mcp_coder.hub.core.engine_publish`
  (the module's own `logger`). The cycle code (`_finish_cycle`, `_cycle_runner`) and
  `start` / `_loop` stay in `engine.py` and keep logging on `mcp_coder.hub.core.engine`.
- **Public surface unchanged.** `engine.__all__` stays the same. Callbacks
  (`SourceRunner(publish=..., active_pause=..., pause=...)`, `ActionRunner(merge=..., publish=...)`)
  and the UI protocols (`HubEngineLike`, `ToggleTarget`) resolve through inheritance. Docs that
  name `HubEngine._publish` / `HubEngine.set_local_favourite` stay valid. No doc changes.
- **Tests mirror the source.** `test_engine_cycles.py` keeps the direct `CycleRunner` tests
  (it maps to `engine_cycles.py`). The engine-level cycle runs and the triggered-cycle
  tests move to two new files. The `repo_full_names` test moves to `cycles/test_base.py`.
  The shared helpers stay in `test_engine_cycles.py` and the new files import them.

## Files

| Action | Path |
|--------|------|
| create | `src/mcp_coder/hub/core/engine_publish.py` |
| create | `src/mcp_coder/hub/core/engine_commands.py` |
| modify | `src/mcp_coder/hub/core/engine.py` |
| modify | `tests/hub/core/test_engine_sources.py` (one logger string) |
| create | `tests/hub/core/test_engine_cycle_runs.py` |
| create | `tests/hub/core/test_engine_cycle_triggers.py` |
| modify | `tests/hub/core/test_engine_cycles.py` |
| modify | `tests/hub/core/cycles/test_base.py` |

No changes to tach, import-linter, `vulture_whitelist.py`, `.large-files-allowlist`, CI or docs.

## Steps

1. `step_1.md` — source split: `EnginePublish`, `EngineCommands`, `HubEngine(EngineCommands)`,
   plus the one logger string in `test_engine_sources.py`.
2. `step_2.md` — test split: `test_engine_cycles.py` → itself + `test_engine_cycle_runs.py` +
   `test_engine_cycle_triggers.py`, and one test → `cycles/test_base.py`.

The steps are independent; each is one commit.

## Acceptance (from the issue)

- `check_file_size(max_lines=650)` passes for `engine.py`, both new source modules and every
  test file named above.
- Compact diff shows only moves, imports and the allowed edits.
- Collect-only count: 32 tests in `test_engine_cycles.py` before == the sum over
  `test_engine_cycles.py`, `test_engine_cycle_runs.py`, `test_engine_cycle_triggers.py` and
  the one test added to `cycles/test_base.py` after.
- The project's checks pass, including the `hub_ui_integration` tests.
