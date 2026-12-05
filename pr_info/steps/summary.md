# Summary: Add the `Epic` ignore label with an epic flag; expose ignore-label metadata (#1566)

Part of epic #1561 (step G4). Requirements R-90, R-20 / R-21 (data side); decisions D-92, D-20, D-13.

## Goal

- A new ignore label `Epic` exists in `labels.json`; `gh-tool define-labels` creates it in every repo (existing logic, no code change there).
- `Epic` and `Overview` carry `"epic": true`, so later code (hub F5) finds epics by the flag, not by a hard-coded name.
- The label loader hands out full ignore-label entries (name, colour, description, epic flag) as typed, immutable objects, so the hub can explain why an issue is held (R-21).

## Architectural / design changes

- **New typed value object** `IgnoreLabel` in `mcp_coder.config.label_config`: a `@dataclass(frozen=True)` with `name`, `color`, `description`, `epic: bool = False`. Frozen dataclass, not a TypedDict, because F5 puts it into an immutable, hashable snapshot.
- **Three new read-only accessors** on the raw `labels_config` dict, all in file order, all returning empty when `ignore_labels` is absent:
  - `get_ignore_label_specs(labels_config) -> list[IgnoreLabel]`
  - `ignore_labels_by_name(labels_config) -> dict[str, IgnoreLabel]` keyed by `name.lower()` (F5 builds it once for `LabelCatalogue`; callers look up `label.lower()`)
  - `get_epic_label_names(labels_config) -> list[str]` (entries with `epic: true`)
- **New optional schema field** `epic` (bool) on ignore labels; `_validate_ignore_labels()` rejects a non-bool value.
- **Unchanged on purpose:**
  - `get_ignore_label_names()` and all its callers; the hold checks (`ignore_reason()`, `ignore_reasons()`, `get_matching_ignore_label()`) already compare case-insensitively against the bundled names, so `Epic` is held everywhere without code changes.
  - `define_labels.py` logic: `execute_define_labels()` already turns every `ignore_labels` entry into a `(name, color, description)` tuple and creates missing ones; the `epic` key is never sent to GitHub.
  - `Overview` description: left as is (changing it would only make every `define-labels` run log `ignore_differs`, since existing ignore labels are never updated).
  - The numbered "Checks:" list in `validate_labels_config()`' docstring (S1 / F3 also edit it); the new rule is documented in `_validate_ignore_labels()`' docstring.

## Files

Modified (no new source modules, no new folders):

| File | Change | Step |
|------|--------|------|
| `src/mcp_coder/config/label_config.py` | `IgnoreLabel`, 3 accessors, `epic` validation | 1 |
| `src/mcp_coder/config/labels.json` | `Epic` entry; `"epic": true` on `Overview` | 1 |
| `tests/config/test_label_config.py` | accessor, validation and bundled-config tests; `test_names` | 1 |
| `tests/workflow_utils/test_issue_helpers.py` | bundled-config `ignore_reason()` test for `Epic` | 1 |
| `tests/cli/commands/test_define_labels_execute.py` | mocked `define-labels` run creating `Epic` | 1 |
| `src/mcp_coder/cli/gh_parsers.py` | epilog names `Epic` | 2 |
| `src/mcp_coder/config/labels_schema.md` | `epic` field in example and table | 2 |
| `docs/getting-started/label-setup.md` | `Epic` row; `Overview` still accepted | 2 |
| `docs/cli-reference.md` | `gh-tool define-labels` lists `Epic` | 2 |
| `docs/repository-setup/github.md` | ignore-label list names `Epic` | 2 |
| `tools/jenkins_status_check.md` | both `Overview` mentions name `Epic` | 2 |
| `.claude/skills/epic_run/SKILL.md` | epic carries `Epic` (or `Overview`) | 2 |

## Steps

1. [step_1.md](step_1.md) — `IgnoreLabel`, accessors, `epic` validation, `Epic` in `labels.json`, tests (TDD).
2. [step_2.md](step_2.md) — help text and docs name `Epic`; `Overview` still accepted.

## Out of scope

Finding epics / work groups (F5), relabelling or removing `Overview` (P3), changing how ignore labels hold issues, syncing a changed `Overview` description to GitHub. After merge: run `gh-tool define-labels` (dry run first) in every repo.
