# review-implementation review log 2

## Round 1 — 2026-12-06

**Findings**:

tests/cli/commands/test_define_labels_actions.py:256 — low — The script-fragment test covers neither the cross-repo `owner/repo#N` naming (`repository_url` split / `here` comparison) nor the specific fallback to `promotes_to` when the `issue_dependencies_summary` read fails. It only checks a generic `core.warning(`, so two behaviours the issue asked to test are unchecked.
docs/hub/open-decisions.md:23 — low — The "Validation:" list in D-09 leaves out the rule `_validate_promotions()` now enforces: labels that share a `promotes_to` must share `promotes_to_when_blocked`. The decision record no longer matches the code or `labels_schema.md`.

**Decisions**:

tasks

- In tests/cli/commands/test_define_labels_actions.py (around line 256), extend the script-fragment test so it checks (a) cross-repo `owner/repo#N` naming: the `repository_url` split and the `here` comparison that decide whether a blocker is named `#N` or `owner/repo#N`, and (b) the fallback to `promotes_to` when the `issue_dependencies_summary` read fails. Assert the specific fallback code path, not only a generic `core.warning(`.
- In docs/hub/open-decisions.md D-09 (around line 23), add to the 'Validation:' list the rule that `_validate_promotions()` enforces: labels that share a `promotes_to` must also share `promotes_to_when_blocked`. Word it to match `labels_schema.md`.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
