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
