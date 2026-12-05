<!--
title: Add the Epic ignore label with an epic flag; expose ignore-label metadata
repo: MarcusJellinghaus/mcp_coder
labels: [github label, enhancement]
step: G4
depends_on: []
blocks: [F5, P3]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step G4).

## Purpose

Epics are labelled `Overview` today, a name nobody uses for an epic. After this issue a new `Epic` label exists, `gh-tool define-labels` creates it in every repo, and new epics can carry it at once. Both `Epic` and `Overview` are marked `"epic": true` in `labels.json`, so later code (hub work groups, F5) finds epics by the flag, not by a hard-coded name. The loader also hands out the full ignore-label entries (name, colour, description, epic flag), which the hub needs to explain why an issue is held (R-21).

## Scope

- `src/mcp_coder/config/labels.json`, `ignore_labels`:
  - New entry `Epic` (colour and description to pick; description ≤ 100 chars, e.g. "Parent of sub-issues; cannot be implemented by itself. Not processed by mcp-coder."), `"epic": true`.
  - `Overview` gets `"epic": true`; its description may say "use Epic".
  - **Shared file:** S1 and F3 also edit `labels.json` (`workflow_labels`); F3 (`attention` field) and S1 (`promotes_to` replaces `promotable`, D-09) also edit `label_config.py` and `labels_schema.md`. Different sections; whoever merges second rebases.
- `src/mcp_coder/config/label_config.py`:
  - `_validate_ignore_labels()`: optional `epic` must be a bool when present.
  - New typed accessor for the full entries, e.g. `IgnoreLabel` (TypedDict or frozen dataclass: `name`, `color`, `description`, `epic`) and `get_ignore_label_specs(labels_config) -> list[IgnoreLabel]`. Do not name it `get_ignore_labels`: `workflows/vscodeclaude/issues.py` already has a `get_ignore_labels()` returning a lowercase name set.
  - `get_epic_label_names(labels_config) -> list[str]` (entries with `epic: true`).
  - `get_ignore_label_names()` stays as is; existing callers (`cli/commands/coordinator/core.py`, `coordinator/issue_stats.py`, `workflows/vscodeclaude/issues.py`, `jenkins_tools/watch_labels.py`, `workflow_utils/issue_helpers.py` via callers) are unchanged.
- `src/mcp_coder/cli/commands/define_labels.py`: no logic change expected. `execute_define_labels()` already turns every `ignore_labels` entry into a `(name, color, description)` tuple and `apply_labels()` creates the missing ones (`calculate_ignore_label_changes()` → `ignore_created`). The extra `epic` key is not sent to GitHub. Add a test that `Epic` lands in `ignore_created` when absent.
- `src/mcp_coder/cli/gh_parsers.py` (~line 45): help text "Create missing ignore labels (Overview, blocked, wait)" → include `Epic`.
- Docs (say `Epic`; `Overview` still accepted until Phase 2):
  - `src/mcp_coder/config/labels_schema.md`: top-level example and "Ignore-label Fields" table get the `epic` field.
  - `docs/getting-started/label-setup.md` "Ignore labels" table.
  - `docs/cli-reference.md` `gh-tool define-labels` (line ~626 lists `Overview`, `blocked`, `wait`).
  - `docs/repository-setup/github.md` (~line 204, the list of ignore labels to confirm).
  - `.claude/skills/epic_run/SKILL.md` "Series and dependencies": "The epic carries the ignore label" → name `Epic` (or `Overview`).
- Tests to update: `tests/config/test_label_config.py` (`get_ignore_label_names` on the bundled config expects `["Overview", "blocked", "wait"]`, ~line 636), plus new tests for the accessors and the validation of `epic`.

## Requirements covered

- **R-90** `Epic` label, an ignore label like `Overview`; entries carry `"epic": true`.
- **R-20 / R-21** (data side) every hold reason from `ignore_labels` is available with name, colour and description.

## Out of scope

- Finding epics and building work groups in the hub: F5.
- Treating any issue with sub-issues as a parent: F5 (needs MW1).
- Relabelling existing `Overview` issues and removing `Overview`: P3.
- Changing how ignore labels hold issues: none (D-13: `blocked` and `wait` stay).

## Acceptance criteria

- [ ] `labels.json` has an `Epic` ignore label with `"epic": true`; `Overview` has `"epic": true`; `blocked` and `wait` have no flag (or `false`).
- [ ] `validate_labels_config()` rejects a non-bool `epic`; the bundled config validates.
- [ ] `get_ignore_label_specs()` returns all ignore labels with name, colour, description and epic flag, in file order; `get_epic_label_names()` returns `["Overview", "Epic"]` (file order) for the bundled config.
- [ ] `gh-tool define-labels --dry-run` on a repo without `Epic` lists it under ignore labels to create; a real run creates it; existing ignore labels are still never updated.
- [ ] An issue labelled `Epic` is skipped by the coordinator, vscodeclaude, PR-health and issue-stats exactly like `Overview` (existing `ignore_reason()` path; one test per caller is enough where a test with `Overview` exists).
- [ ] Docs and `gh_parsers.py` help name `Epic`; `Overview` described as still accepted.
- [ ] pylint, mypy, pytest (fast set), lint-imports and tach pass.

## Decisions

- D-92 (decided): add `Epic` now, flag `"epic": true`, remove `Overview` in Phase 2.
- D-20 (decided): both `Epic` and `Overview` carry `"epic": true`, as drafted above. `Overview` also carries non-epic tracking issues (#544, #1363); the hub treats an epic-flagged issue without sub-issues as an ordinary issue (no group, no progress — F5), so no relabelling migration is needed.
- D-13 (decided): hold reasons come from `ignore_labels`; no fixed list in code.
- To settle in analysis: `Epic` colour (reuse `Overview`'s `d4c5f9` or a new one); accessor names.
- Note: GitHub's current `Overview` description differs from `labels.json`; `define-labels` only logs that (`ignore_differs`). Not changed here.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-20, R-21, R-90), docs/hub/architecture.md (§3 Core model: Held, Work groups), docs/hub/open-decisions.md (D-13, D-92).
- Epic {{EPIC}}; depends on nothing; blocks {{F5}}, {{P3}}.
- Shares `src/mcp_coder/config/labels.json` with {{S1}} and {{F3}}.
