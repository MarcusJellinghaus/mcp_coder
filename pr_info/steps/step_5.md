# Step 5 — Docs: architecture §3 / §6 and the `log.level` data-inventory row

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only. Steps 1–4 are done.
> Docs only, no code change. Run the fast pytest run from `CLAUDE.md` to confirm nothing breaks, then commit with message
> `docs(hub): document log view, level rule and saved log level (#1579)`.

## WHERE

- `docs/hub/architecture.md`
- `docs/hub/data-inventory/hub-memory-and-settings.md`

## WHAT

### `docs/hub/architecture.md`

1. §3 table, row "Toolbar toggles, menu entries": replace "(F6, F8)" with "(F8)". F6 adds no menu entry.
2. §3 table, row "Log handlers": replace "Handlers `build_engine` attaches to the root logger" with "Handlers `build_engine` builds and `HubEngine.start()` attaches to the root logger (`stop()` detaches and closes them)". Keep "H1b's rotating `hub.log`, F6's ring buffer".
3. §6 Logging: keep the `setup_logging` bullet and the "Launch logs … stay where they are" bullet. Replace the ring-buffer and runtime-level bullets with:
   - **Ring buffer:** `RingBufferHandler` (`hub/core/log_buffer.py`, Qt-free) keeps the last 2000 lines as sequence-numbered `LogLine`s. F6's log dock pulls newer lines with `snapshot_since` after one bridge `invoke` per burst. It filters by minimum level, text and "launches only" (`mcp_coder.hub.launch`, `mcp_coder.hub.bot`), copies lines and opens `hub.log` or its folder.
   - **Runtime level (R-82):** setting the root logger level alone does not set the log level, for two reasons:
     - loggers with an explicit level ignore it;
     - the console handler has its own level.

     The rule (`set_log_level`):
     - the `hub_file` and `log_buffer` handler levels are set to the chosen level;
     - the root level is set to `min(chosen, console level)`, where the console level is the lowest level among the other root handlers, or the chosen level when there are none.

     The file keeps what was already written. Choices: DEBUG / INFO / WARNING / ERROR, set from the log dock's level combo.
   - **Start level:** each handler factory sets its own handler's level from `hub.json` `log.level`. `run_hub` calls `set_log_level` right after `engine.start()`. An invalid saved value means INFO plus one warning. The saved level always wins for `hub.log` and the buffer; `--log-level` sets the console only.
   - **Pinned loggers:** F4's four loggers (`mcp_coder.workflows.coordinator`, `…jenkins_operations.executor`, `…workflows.pr_health.checks`, `…workflow_utils.branch_linkage`) stay at WARNING whatever level is chosen. DEBUG or INFO in the dock does not show their lower records.
   - **Buffer size:** a Jenkins outage (F2, one WARNING per 10 s) can push older lines out of the 2000-line buffer within hours. `hub.log` keeps everything.

### `docs/hub/data-inventory/hub-memory-and-settings.md`

In the `hub.json` `log.level` row (the line starting with `` | `hub.json` `log.level` ``), change only these cells:
- "Written by": `user (menu)` → `user (log dock level combo)`.
- "Shown as / actions": `"Set log level" menu` → `level combo in the log dock`.
- "Notes / risks": `` `--log-level` vs saved level: precedence unstated `` → `` saved `log.level` always wins for `hub.log` and the log view; `--log-level` sets the console only ``.

Leave the other cells and rows unchanged.

## HOW / ALGORITHM / DATA

Not applicable (docs only). Keep the surrounding style: short bullets, no change history in the text.
