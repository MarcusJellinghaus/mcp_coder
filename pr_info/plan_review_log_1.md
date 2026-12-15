# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

`pr_info/steps/step_3.md:39` — medium — The fallback for going over 750 lines doesn't work. Moving the selection loop into a private helper in the same `pr_health.py` adds lines rather than removing them, and the file is already at 734 lines. The new `__init__` signature, the two assignments, the condition and the docstring line add about 12 more lines, which leaves very little room. The issue says to move helpers into `pr_health_rules.py` / `open_prs.py`, but the plan says "do not move other code". Change the line-limit fallback to move code into one of those files. Keep the same-file helper only as the fix for C901.

`pr_info/steps/step_1.md:66` — low — The issue's Done-when asks for a test that a closed watched issue stays in `snapshot.issues` after a full refresh. The plan tests only `result.issues` at source level, and no engine-level test covers it in steps 1 or 6.

`pr_info/steps/step_5.md:48` — low — If every key given to `set_keys` is from an unconfigured repo, `canon` comes out empty and the scope silently switches to all-builds mode (Show on for repos with an executor job path, favourites `[]`). A non-empty input made entirely of unknown keys should not be treated as the empty set. Either keep the previous state for that case, or document it and test it.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 39), change the fallback for going over the 750-line limit. It must move existing helper code out of pr_health.py into pr_health_rules.py or open_prs.py, as the issue specifies. Remove the 'do not move other code' constraint for this fallback. Keep the same-file private helper only as the C901 complexity fix.
- In pr_info/steps/step_1.md (around line 66) or step_6.md, add an engine-level test from the issue's Done-when: after a full refresh, a closed watched issue stays in snapshot.issues. Asserting only result.issues at source level is not enough.
- In pr_info/steps/step_5.md (around line 48), specify that when set_keys receives a non-empty input whose keys all belong to unconfigured repos, the previous scope state is kept. It must not fall through to all-builds mode. Add a test for that case.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

`pr_info/steps/step_5.md:56` — low — `set_keys` writes `repos.<n>.show` only for the repos in the registry at the time of the call. `RegistryLoader` re-reads `config.toml` when it changes, so a repo added to the config during a watch keeps the built-in Show default, gets issue-cache polls and adds rows outside the watched set. Either state this limit in the `WatchScope` docstring or re-apply Show when the registry changes.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 56), make the WatchScope docstring state a known limit: set_keys writes repos.<n>.show only for the repos in the registry at call time. A repo that RegistryLoader picks up from config.toml during a watch keeps the built-in Show default and is not limited to the watched set. Do not add re-apply logic.

**Changes**:

applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
