# review-plan review log 1

## Round 1 — 2027-01-01

**Findings**:

pr_info/steps/step_2.md:90 — medium — The leak test only covers broken files, but the issue's "Done when" also requires that a made-up secret given as a wrong-type value appears in neither status bar, tooltip nor diagnostics; step 1 only checks the `get_config_values()` and `verify` messages. Add a hub case with a wrong-type value in a repo section, which reaches `registry.errors`, `RepoState.error`, the last-fetch tooltip and diagnostics.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around the leak test at line 90), add a hub test case where a made-up secret is given as a wrong-type value in a repo section of config.toml. Assert that the secret appears in neither the status bar, the tooltips (including the last-fetch tooltip) nor diagnostics, covering the path through `registry.errors` and `RepoState.error`.

**Changes**:

applied
applied

## Round 2 — 2027-01-01

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
