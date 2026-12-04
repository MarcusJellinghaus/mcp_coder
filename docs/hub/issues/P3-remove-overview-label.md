<!--
title: Remove the Overview label across repos once epics carry Epic
repo: MarcusJellinghaus/mcp_coder
labels: [github label, chores, cross-repo-refactoring]
step: P3
depends_on: [G4]
blocks: []
-->

**Blocked by** {{G4}}. Part of epic {{EPIC}} (step P3, Phase 2).

## Purpose

G4 adds `Epic` and flags both `Epic` and `Overview` with `"epic": true`; the hub shows an epic-flagged issue as an epic only when it has sub-issues (D-20). Keeping two labels for one meaning still confuses people and tools, and `Overview` is also used on issues that are not epics (tracking lists, analyses, chore lists). After this issue every repo has `Epic` only, and each former `Overview` issue carries the label that matches what it is.

## Scope

**1. Migrate open issues** (GitHub search `label:Overview is:open`, per repo; snapshot of 2026-12-04):

| Repo | Issues |
|---|---|
| mcp_coder | #1434, #1398, #1363, #1280, #1192, #1163, #1038, #816, #671, #544, #367, #362, #79 |
| mcp-tools-sql | #69, #11 |
| agent-workbench | #13, #12 |
| claude-mode-gate | #16 |
| mcp-workspace, mcp-coder-utils, mcp-tools-py, AutoRunner, mcp-config | none |

Per issue, replace `Overview` with:
- `Epic` — it has sub-issues or is titled / used as an epic (e.g. #1280, #1192, #1163, #1038, agent-workbench #12, #13).
- the favourite label (F11) — never-closed lists that should always be visible (e.g. #544 general chore list), if F11 has landed.
- `wait` — tracking or follow-up lists that must stay out of sessions and dispatch (e.g. #1434, #1398, #671).
- nothing — if it should simply be closed or become a normal issue (e.g. analyses like #1363, old reviews #362 / #367); decide per issue.

Re-run the search for every repo in `[coordinator.repos.*]` and every reference project at the time of the issue; the table is a starting point. Closed issues are left alone (deleting the label strips it from them; acceptable).

**2. mcp_coder code and data**:
- `src/mcp_coder/config/labels.json`: drop the `Overview` entry from `ignore_labels`.
- `src/mcp_coder/cli/gh_parsers.py`: `define-labels` epilog "(Overview, blocked, wait)" → "(Epic, blocked, wait)".
- Tests asserting the bundled set: `tests/config/test_label_config.py` (bundled ignore names), `tests/cli/commands/conftest.py`, `tests/cli/commands/test_define_labels_format.py`. Tests that use `Overview` only as a sample ignore label (`tests/workflows/vscodeclaude/test_issues*.py`, `tests/workflow_utils/test_issue_helpers.py`, `tests/cli/commands/coordinator/test_core_eligibility.py`) may stay or switch to `Epic`.
- Docs: `docs/cli-reference.md` (define-labels), `docs/getting-started/label-setup.md` (ignore-label table), `docs/repository-setup/github.md` (label checklist), `docs/hub/requirements.md` / `architecture.md` / `open-decisions.md` (mark R-90 / D-92 done), `docs/hub/issues/README.md` (push procedure).

**3. Delete the label on GitHub, per repo**: `gh-tool define-labels` only creates missing ignore labels (`calculate_ignore_label_changes` never deletes), so removing it from `labels.json` leaves the label in place. Delete it by hand (`gh label delete Overview --repo …`) after step 1, or add a one-off delete option — settle in analysis; by hand is enough for ~9 repos.

Order: G4 released in every repo (`Epic` exists) → migrate issues → mcp_coder release without `Overview` → delete the label per repo.

## Requirements covered

- R-90 (Phase 2 part): `Overview` removed once every repo uses `Epic`.
- D-92, D-15: remove `Overview` in Phase 2.

## Out of scope

- Creating `Epic` and the `"epic": true` flag: G4.
- Favourite label: F11.

## Acceptance criteria

- [ ] No open issue in any configured repo or reference project carries `Overview`; each was relabelled or closed deliberately.
- [ ] `labels.json` has no `Overview`; `define-labels` help and docs name `Epic`; tests green.
- [ ] The `Overview` label no longer exists in any repo.
- [ ] The hub lists the same epics before and after (spot check: #1280, #1192, #1163).

## Decisions

- D-92 decided: add `Epic` now, remove `Overview` in Phase 2.
- Open: per-issue target label for non-epic `Overview` issues; manual deletion vs. a define-labels delete option.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-90), `docs/hub/open-decisions.md` (D-92, D-15).
- Code: `src/mcp_coder/config/labels.json`, `src/mcp_coder/config/label_config.py`, `src/mcp_coder/cli/commands/define_labels.py`.
- Epic {{EPIC}}; depends on {{G4}} (`Epic` label and flag).
