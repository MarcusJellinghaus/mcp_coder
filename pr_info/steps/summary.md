# Summary — #1681: split `src/mcp_coder/cli/commands/define_labels.py` (746 lines)

Part of epic #1629. Pure move: no logic change. Rules:
`.claude/knowledge_base/refactoring_principles.md` and
`docs/processes-prompts/refactoring-guide.md`. Goal: every file well below 650 lines.

## Architectural / design changes

`define_labels.py` does three things for `execute_define_labels`. After the split, each
concern lives in its own flat sibling module, next to the existing `define_labels_actions.py`:

| Module | Concern | Symbols | GitHub API |
|---|---|---|---|
| `define_labels_sync.py` (new, ~270 lines) | sync workflow / create-only labels to GitHub | `_log_dry_run_changes`, `calculate_label_changes`, `calculate_ignore_label_changes`, `apply_labels` | `LabelsManager` |
| `define_labels_validation.py` (new, ~230 lines) | initialize and validate open issues | `ValidationResults`, `check_status_labels`, `initialize_issues`, `calculate_elapsed_minutes`, `check_stale_bot_process`, `validate_issues` | `IssueManager`, `IssueEventType` |
| `define_labels.py` (kept, ~285 lines) | CLI entry point + summary output | `logger`, `format_validation_summary`, `execute_define_labels` | `IssueManager` (constructs it) |
| `define_labels_actions.py` (unchanged) | GitHub Action file generation | — | — |

Dependency direction (no cycles): `define_labels` → `define_labels_sync`,
`define_labels_validation`, `define_labels_actions`. The new modules do not import
`define_labels`. Each new module has its own `logger = logging.getLogger(__name__)`.

- `src/mcp_coder/cli/main.py` keeps `from .commands.define_labels import execute_define_labels`.
- No re-exports: `define_labels.py` imports only what `execute_define_labels` /
  `format_validation_summary` use. It no longer imports `LabelsManager`, so every
  `LabelsManager` patch target moves to `define_labels_sync`.
- `.importlinter` / `tach.toml`: no change (`mcp_coder.cli` is one layer / one tach module).
- Log records of moved functions now carry the new module names; no test or config filters
  on the old logger name.

## Tool usage and the fix-up (applies to both steps)

`mcp__mcp-tools-py__move_symbol` moves the code but its output needs a fix-up:

- It rewrites call sites and type hints to module-qualified names
  (`define_labels_sync.apply_labels(...)`, `-> define_labels_validation.ValidationResults`)
  in `define_labels.py` and in tests that import a moved symbol → convert back to plain
  `from .define_labels_sync import …` / `from mcp_coder.cli.commands.define_labels_sync import …`
  imports, so the diff shows imports only.
- It adds `from mcp_coder.cli.commands.define_labels import logger` to the new module → remove
  it and define `logger = logging.getLogger(__name__)` (import cycle otherwise).
- It writes absolute imports and no module docstring → relative imports (house style of
  `define_labels.py`), add a module docstring.
- Fallback if the fix-up is not reachable: move whole top-level statements by hand
  (refactoring principles, "How to move").

## Files created / modified / renamed

Created:
- `src/mcp_coder/cli/commands/define_labels_sync.py`
- `src/mcp_coder/cli/commands/define_labels_validation.py`

Modified:
- `src/mcp_coder/cli/commands/define_labels.py` — symbols removed, imports updated
- `tests/cli/commands/test_define_labels.py` — module docstring: one file name replaced
- `tests/cli/commands/test_define_labels_execute.py` — 3 `LabelsManager` patch targets
- `tests/cli/commands/test_define_labels_format.py` — `ValidationResults` import
- `docs/hub/data-inventory/holds.md`, `jenkins.md`, `status-label.md` — 5 `define_labels.py:<line>` references

Renamed (`mcp__mcp-workspace__move_file`; content unchanged apart from imports and patch targets):

| Old | New | Step |
|---|---|---|
| `tests/cli/commands/test_define_labels_label_changes.py` | `test_define_labels_sync.py` | 1 |
| `tests/cli/commands/test_define_labels_ignore.py` | `test_define_labels_sync_ignore.py` | 1 |
| `tests/cli/commands/test_define_labels_validate.py` | `test_define_labels_validation.py` | 2 |
| `tests/cli/commands/test_define_labels_status.py` | `test_define_labels_validation_status.py` | 2 |
| `tests/cli/commands/test_define_labels_staleness.py` | `test_define_labels_validation_staleness.py` | 2 |

Not touched: `main.py`, `define_labels_actions.py`, `test_define_labels_actions.py`,
`test_define_labels_config.py`, `test_define_labels_summary.py`,
`tests/config/test_label_config.py`, `docs/architecture/dependencies/pydeps_graph.dot`
(generated), `vulture_whitelist.py`, `.large-files-allowlist`, `.importlinter`, `tach.toml`.

## Steps

1. `step_1.md` — move label sync to `define_labels_sync.py` + its tests.
2. `step_2.md` — move issue validation to `define_labels_validation.py` + its tests + docs rows.

Each step is one commit and leaves all checks green. The steps are independent moves; docs
rows go into step 2 because their line numbers are final only after both moves.

## Testing approach (TDD for a pure move)

No new tests: the existing tests are the specification. Per step: record the test count of
the affected test files first, then move, retarget the tests (rename, imports, patch targets),
and prove the same tests pass in their new files with the same count.
