# Step 7 — Docs and skills

## LLM prompt

Read `pr_info/steps/summary.md` (behaviour change and design changes) and this file. Implement step 7
only: update the skills and hub docs listed below to the new `stuck` meaning, the waiting line, `--idle`
for waiting pickups, and the new location of `WORKFLOW_MAPPING`. Docs only, no code. Keep the
existing style of each file (tables, terse lines). Run `run_format_code` (no-op for markdown is fine)
and pytest on `tests/config` (skill-table tests read some skill files); commit once.

## WHERE / WHAT

- `.claude/skills/jenkins_watch/SKILL.md`
  - Label-rule paragraph (step 1): the 10-min quiet limit stays only for `status-10` (`your-turn`) and
    entries without a Jenkins listing; a bot label is `stuck` when it disagrees with its builds (the
    hub's rule: busy label with no build of its step ~3 min after the label was seen; or the step's
    build ended and the label did not move on); a waiting pickup label prints a `waiting: …` line and
    can end `idle`.
  - RESULT table: `stuck <label> (<reason>)` → report the label and the reason, suggest checking the
    coordinator job / the build.
  - `idle` row: a pickup label (`bot_pickup`) ending `idle` twice in a row with the same label (from
    your own `github_issue_view` re-read; `RESULT: idle` names no label) → report to the user instead
    of restarting the watch.
- `.claude/skills/epic_run/SKILL.md` — "Stops that need the user": `stuck` row with the reason; move
  the untrusted-body cause to the waiting pickup label, which now ends `idle`; same "idle twice in a
  row for the same pickup label → report" rule.
- `.claude/skills/epic_run/watch_list_mode.md` — the `stuck <entries>` row: meaning
  `a bot label disagrees with its builds (reason in parentheses, before ; listed)`; add the idle rule
  for waiting pickup entries.
- `docs/hub/architecture.md` (line with `workflow_constants.py`, `WORKFLOW_MAPPING`): mapping now in
  `config/workflow_mapping.py`; Jenkins watch uses `check_label_mismatch` via
  `jenkins_tools/watch_stuck.py`.
- `docs/hub/data-model.md` (`dispatch` row, "moves to `workflows/coordinator`, G1") → lives in
  `config/workflow_mapping.py` (F15).
- `docs/hub/data-inventory/status-label.md` (`dispatch` row, `workflow_constants.py:41`) → new path.
- `docs/hub/data-inventory/jenkins.md` — "One stuck rule (D-05)" bullet: done, the watch uses the rule
  (F15); `newest_finished_of_step` row: mapping location `config/workflow_mapping.py`.
- `docs/hub/data-inventory/hub-memory-and-settings.md` — the watch analogue of
  `RowMemory.status_first_seen_at` is `Entry.status_first_seen_at` (not `Entry.last_active`).

Search before editing: `search_files` for `workflow_constants`, `COORDINATOR_IDLE_MINUTES`,
`last_active` and `stuck` in `docs/` and `.claude/skills/`; every hit that describes the old behaviour
or path gets updated (skip `docs/architecture/dependencies/pydeps_graph.dot`, it is generated).

## HOW / ALGORITHM / DATA

Not applicable (docs only).
