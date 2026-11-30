# review-plan review log 1

## Round 1 — 2026-11-30

**Findings**:

pr_info/steps/step_2.md:69 — low — The ignore-label create loop calls `create_label(name, color, description)` but never says where `color`/`description` come from. The existing `target_map` holds only workflow labels, so reusing it raises `KeyError`. State that an ignore-label lookup is built from the `ignore_labels` parameter.
pr_info/steps/step_2.md:58 — low — The Unchanged comparison `found == (name, same color after lstrip("#").lower(), desc)` doesn't say both colors get normalised, the GitHub one and the `labels.json` one. Spell out `found_color.lstrip("#").lower() == color.lstrip("#").lower()`, with exact-case name and exact description comparison.

**Decisions**:

tasks

- In pr_info/steps/step_2.md near line 69, state that the ignore-label create loop takes `color`/`description` from a lookup built from the `ignore_labels` parameter, not from `target_map`, which holds only workflow labels and would raise `KeyError`.
- In pr_info/steps/step_2.md near line 58, rewrite the Unchanged comparison so it normalises both colours: `found_color.lstrip("#").lower() == color.lstrip("#").lower()`. Keep the exact-case name comparison and the exact description comparison.

**Changes**:

applied
applied
applied

## Round 2 — 2026-11-30

**Findings**:

pr_info/steps/step_2.md:120 — low — The "never updated" test is only meaningful if the mocked `get_labels()` already returns one ignore label that differs from its config. Without that, the `update_label`/`delete_label` assertions pass even when the code is wrong. The plan should say the fixture includes a differing ignore label, e.g. `("blocked", "000000", "x")`, plus an obsolete `status-*` label so `delete_label` gets called and the call-order check can run.

**Decisions**:

tasks

- In pr_info/steps/step_2.md near line 120, state that the mocked `get_labels()` fixture for the "never updated" test returns an ignore label whose config differs from GitHub's, e.g. `("blocked", "000000", "x")`, so the `update_label`/`delete_label` assertions fail when the code is wrong. State that it also returns an obsolete `status-*` label, so `delete_label` gets called and the call-order check runs.

**Changes**:

applied
applied

## Round 3 — 2026-11-30

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
