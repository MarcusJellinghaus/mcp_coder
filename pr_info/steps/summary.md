# Summary — #1568 Analysed, awaiting blocker: `status-01b`, set by approval when the issue is held

Part of epic #1561 (step S1). Decisions: D-09, D-13, D-23 in `docs/hub/open-decisions.md`; requirement R-106 in `docs/hub/requirements.md`.

## Goal

An issue analysed while it has an open native "blocked by" link must be re-analysed after the blocker merges, before planning. Approval therefore parks such an issue at the new label `status-01b:analysed-awaiting-blocker` instead of `status-02:awaiting-planning`. While it is blocked, no bot picks it up and vscodeclaude opens no session. Once the last open blocker closes, vscodeclaude opens a session with `/issue_analyse_supervisor`, which re-analyses the issue and approves it to `status-02`.

Ignore labels (`blocked`, `wait`, `Overview`, …) keep today's meaning. Approval still sets 02 and nothing is parked.

## Architectural / design changes

1. **Data-driven `/approve` targets (D-09).** Two optional fields on `workflow_labels` entries in `labels.json`, both holding label names:
   - `promotes_to`: the target of `/approve`.
   - `promotes_to_when_blocked`: the target when the issue has an open native blocker.

   They replace the boolean `promotable`. Its target used to be "the next entry in the list", so list order no longer matters.
2. **Single reader.** `get_promotions(config) -> list[tuple[str, str, str | None]]` in `config/label_config.py` is the only consumer-facing reader of the two fields. It feeds `build_promotions()` → the `/approve` Action generator, the skill-table test, and later G6's dispatch gate (#1570). `validate_labels_config()` reads the raw fields so it can reject what `get_promotions()` assumes is valid:
   - unknown target
   - `failure` target
   - `promotes_to_when_blocked` without `promotes_to`
   - labels sharing a `promotes_to` but with different `promotes_to_when_blocked`
3. **New label** `status-01b:analysed-awaiting-blocker`, `internal_id: analysed_awaiting_blocker`.
   - Category `human_action`, so the coordinator never dispatches it and the issue-stats / Jenkins-watch code paths need no change.
   - `vscodeclaude.commands: ["/issue_analyse_supervisor"]`.
   - The existing hold logic (`ignore_reason()` / `has_open_blocker()`) already keeps bots and sessions away while it is held. No production code change in the coordinator or vscodeclaude; only tests.
4. **`/approve` GitHub Action script is now plain JavaScript.**
   - The script is a raw Python string constant with one placeholder, `__PROMOTIONS__`, filled with `json.dumps({current: {"to": ..., "whenBlocked": ...}})`. This replaces a large f-string with doubled braces, so there's no `{{ }}` / `${{` escaping to get wrong.
   - For an entry with `whenBlocked`, the script reads the open-blocker count from `issue_dependencies_summary` (`GET` issue) and names readable open blockers from `GET …/dependencies/blocked_by` (`per_page: 100`, filtered to `state === "open"`).
   - It picks `whenBlocked` or `to` and comments with a generic "promoted to", "parked at", "still blocked by" or "blocked by N issue(s) the token cannot read" message.
   - If the count lookup fails, it falls back to `to`.
   - The "Cannot promote" status list is built in JavaScript from `Object.keys(promotions)`.
5. **Skill-level parking.** `/issue_approve` (and through it the `issue-approver` agent used by `/issue_analyse_supervisor`) chooses the target from a 3-column table, current / next / next when blocked. The choice depends on the `Blocked by:` line of `github_issue_view`. A test keeps that table equal to `get_promotions()` on the bundled `labels.json`, so the targets are defined once (in data).

Accepted design cost (decision B, D-23): the blocker check exists in three places — skill prose, the Action script, and Python (G6, out of scope here).

## Files created / modified

### Source
| File | Change |
|---|---|
| `src/mcp_coder/config/labels.json` | `promotable` → `promotes_to`; new 01b entry; `promotes_to_when_blocked` on 01 and 01b |
| `src/mcp_coder/config/label_config.py` | new `get_promotions()`; promotion rules in `validate_labels_config()` (new helper `_validate_promotions()`) |
| `src/mcp_coder/config/labels_schema.md` | `promotes_to` / `promotes_to_when_blocked` rows replace `promotable` |
| `src/mcp_coder/cli/commands/define_labels_actions.py` | `build_promotions()` via `get_promotions()`; `generate_approve_command_yml()` uses a plain-JS template |
| `src/mcp_coder/cli/gh_parsers.py` | help text: `promotes_to` targets |

### Generated / committed workflow
| File | Change |
|---|---|
| `.github/workflows/approve-command.yml` | regenerated (step 3) |
| `docs/getting-started/label-setup.md` | snippet regenerated (step 3); `promotable` wording (step 1) |
| `docs/repository-setup/github.md` | snippet regenerated (step 3) |

### Skills / agents
| File | Change |
|---|---|
| `.claude/skills/issue_approve/SKILL.md` | 3-column table, blocker rules, label-missing retry, report |
| `.claude/skills/issue_analyse_supervisor/SKILL.md` | "After approval" note covers 01b |
| `.claude/skills/epic_run/SKILL.md` | Approvals, Analysis ending, Resume, write lists |
| `.claude/agents/issue-approver.md` | unchanged (it follows `issue_approve/SKILL.md`) |

### Docs
| File | Change |
|---|---|
| `docs/architecture/architecture.md` | `promotable` → `promotes_to` |
| `docs/processes-prompts/github_Issue_Workflow_Matrix.html` | card for 01b; 01 card exits |
| `docs/processes-prompts/processes/01-issue-discussion.md` | 01b in status table / transitions / commands; constraint about restarting a 01b session |
| `docs/processes-prompts/claude_cheat_sheet.md` | approve / supervisor rows mention 01b |
| `docs/processes-prompts/development-process.md` | "approves (→ 02)" → 02 or 01b |
| `docs/hub/open-decisions.md` | D-09 comment texts |

### Tests
| File | Change |
|---|---|
| `tests/config/test_label_config.py` | new promotion validation tests, `get_promotions()` tests, `promotable` in `DEPRECATED_FIELDS`, 01b label definition |
| `tests/config/test_issue_approve_skill_table.py` | **new**: skill step-3 table == `get_promotions()` |
| `tests/workflows/config/test_labels.json` | `promotable` → `promotes_to` |
| `tests/cli/commands/test_define_labels_actions.py` | 3-tuples, `build_promotions()` from fields, new Action-script assertions |
| `tests/cli/commands/test_define_labels.py` | 48 → 49 labels, ordered names |
| `tests/cli/commands/test_define_labels_label_changes.py` | 47 → 48 created |
| `tests/workflows/vscodeclaude/test_types.py` | 34 → 35 `human_action` labels |
| `tests/workflows/coordinator/test_core_eligibility.py` | 01b never dispatched |
| `tests/workflows/vscodeclaude/test_issues_eligibility.py` | 01b held → no session; unheld → session; `get_vscodeclaude_config()` commands |
| `tests/workflows/vscodeclaude/test_assessment_issue_facts.py` | 01 → 01b session cleaned via the stale path (result = 01 → 02) |

## Steps

1. `promotes_to` replaces `promotable` (generated output unchanged).
2. The `status-01b` label, without approval fields (generated output unchanged).
3. `/approve` Action with the blocked target; approval fields on 01 / 01b; regenerate once.
4. `/issue_approve` skill parks natively blocked issues; skill-table test; supervisor note.
5. Process docs, `epic_run` skill, D-09 text.

## Constraints (all steps)

- No `${{` may appear in the generated `script:`.
- CI never runs the Action's JavaScript; only the live check after merge exercises it.
- The PR commits `.github/workflows/approve-command.yml` (step 3). The push token is assumed to have the `workflow` scope; if the push is rejected for a missing `workflow` scope, stop and report — no workaround.
- `_get_status_priority()` (`workflows/vscodeclaude/issues.py`) stays unchanged: `01b` gives priority 0, like every suffixed label.
- Defaults chosen in planning for the label: emoji `⏳`, `stage_short` `await-blocker`, GitHub colour `34d399`, `vscodeclaude.color` `green`.
- Before every commit: `mcp__mcp-tools-py__run_format_code`; pylint, mypy and the fast pytest set must pass.
