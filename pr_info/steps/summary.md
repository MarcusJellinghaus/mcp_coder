# Summary — #1685 Refactor: split `vscodeclaude/assessment.py` (748 lines)

Part of epic #1629. Pure move: no behaviour change. Rules:
`.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md`.

## Architectural / design change

`src/mcp_coder/workflows/vscodeclaude/assessment.py` holds two concerns. The split
puts each one in its own module:

| Module | Concern | Contents |
|--------|---------|----------|
| `assessment_layers.py` (new, ~360 lines) | Pure assessment layers: liveness → issue state → transition → decision. No IO, no logger. | `IssueFacts`, `UNKNOWN_FACTS_REASON`, `assess_liveness`, `assess_issue_state`, `assess_transition`, `_ineligibility_reasons`, `NO_WINDOW_REASON`, `CONFIRMING_REASON`, `guard_reason`, `decide`, `_decide_unguarded`, `would_delete`, `assess_session` |
| `assessment.py` (kept, ~400 lines) | IO side: builds assessments from detection and the issue cache, the `IssueFacts` producer, applies assessments to the sessions file and audit. | `logger`, `_UNKNOWN_FACTS`, `_github_username`, `build_assessments`, `_log_assessment`, `build_active_session_set`, `render_explain`, `apply_assessments`, `_fetch_issue_individually`, `_issue_facts` |

Dependency direction: `assessment.py` → `assessment_layers.py` (it imports `IssueFacts`
and `assess_session`). `assessment_layers.py` imports only `dataclasses`, `.types` and
`...workflow_utils.issue_helpers.BLOCKED_BY_DEPENDENCY`, so there is no cycle.

Design constraints kept:
- **No logger in `assessment_layers.py`.** The hub's warn-once filter
  (`hub/core/warn_once.py`) lists only `mcp_coder.workflows.vscodeclaude.assessment`;
  all logging stays in `assessment.py`.
- `would_delete` moves with `_decide_unguarded` so no private name is imported across
  modules; `test_assessment_layers.py` (which tests it) now mirrors `assessment_layers.py`.
- `render_explain` stays in `assessment.py` (#1587 deletes it later).
- No backward-compatibility re-exports: every consumer imports moved names from
  `assessment_layers` directly.
- `.importlinter` / `tach.toml`: unchanged (no contract names vscodeclaude submodules).

## Files

Created:
- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py`

Modified (source):
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` — moved block removed, imports, docstring
- `src/mcp_coder/workflows/vscodeclaude/__init__.py` — re-export block split
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py` — `guard_reason` import
- `src/mcp_coder/hub/core/assess/next_action.py` — `would_delete` import

Modified (tests, import lines only — no test moves, no patch strings change):
- fully re-pointed to `assessment_layers`: `tests/workflows/vscodeclaude/conftest.py`,
  `test_assessment_layers.py`, `test_cleanup.py`, `test_detection.py`
- split into an `assessment` and an `assessment_layers` import:
  `test_assessment_hold.py`, `test_assessment_unknown.py`,
  `test_assessment_orchestration.py`, `test_assessment_issue_facts.py`
  — `test_assessment_issue_facts.py` deliberately keeps its import of `_issue_facts`
  (as `_produce_issue_facts`) from `assessment.py`, because `_issue_facts` stays there.
  This departs from the issue's wording ("re-pointed fully"); do not change it back.
- unchanged: `test_rate_limit_reraise.py`, `test_status_unknown.py`, `test_explain.py`,
  `test_sessions.py`

Modified (docs):
- `docs/hub/architecture.md` — one line names `vscodeclaude/assessment_layers.py`

Not touched: `cycle.py`, `hub/core/actions/sessions.py`, `hub/core/sources/sessions.py`,
`hub/core/warn_once.py`, `docs/hub/data-inventory/*.md`, `vulture_whitelist.py`,
`.importlinter`, `tach.toml`, `.large-files-allowlist`.

## Steps

One step (`step_1.md`). The move, the consumer imports and the test imports must land
together: between them the imports are broken, so the state is not solid enough for a
separate commit.

TDD: not applicable — no new behaviour. The existing tests are the safety net; the
test count in `tests/workflows/vscodeclaude/` must stay the same.
