# review-plan review log 1

## Round 1 — 2026-12-04

**Findings**:

- `pr_info/steps/summary.md:53` — low — The plan doesn't write a new violation whose path contains `#`. That decision is fine, but the stated reason is wrong. If such a path were written, `load_allowlist` would cut it to a stale prefix, the next update would rebuild the same text, and it would report "up to date" rather than rewrite the file. Change the reason to the one the issue gives: such a path "cannot be allowlisted".
- `pr_info/steps/step_3.md:47` — low — Test 15 ("a second run reports up to date") needs an allowlist file to exist already, but the plan doesn't say so. If the file is missing and the `#` path is the only violation, the handler prints "no allowlist is needed" instead, so the assertion fails. Set up the test with an existing allowlist that has a header.

**Decisions**:

tasks

- In pr_info/steps/summary.md:53, keep the decision not to write a new violation whose path contains '#', but replace the stated reason with the one the issue gives: such a path cannot be allowlisted. If it were written, load_allowlist would cut it to a stale prefix, the next update would rebuild the same text, and it would report 'up to date' instead of rewriting the file.
- In pr_info/steps/step_3.md:47, make test 15 ('a second run reports up to date') start with an existing allowlist file that has a header. Without that file, a '#' path as the only violation makes the handler print 'no allowlist is needed', so the assertion fails.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-04

**Findings**:

`pr_info/steps/step_3.md:99` — low — The pseudocode `e.removeprefix("﻿")` (and `current.removeprefix("﻿")` at line 104) puts U+FEFF in the quotes as an invisible character. An implementer who copies it can end up with `removeprefix("")`, which does nothing. Write it as `"\ufeff"`, as `summary.md:36` already does by naming U+FEFF. Test 2 would catch the mistake, but only after a failed run.

**Decisions**:

tasks

- In pr_info/steps/step_3.md at lines 99 and 104, replace the invisible U+FEFF character inside the removeprefix quotes with the explicit escape "\ufeff" (e.removeprefix("\ufeff") and current.removeprefix("\ufeff")). An implementer who copies the pseudocode then cannot end up with an empty prefix.

**Changes**:

applied
applied

## Round 3 — 2026-12-04

**Findings**:

NO FINDINGS

I found no critical or high issues in the plan for #419. I checked it against the issue, the knowledge-base principles and the current code:
- The tach dependency on `checks` can be dropped: only `checks/file_sizes.py` imports `mcp_coder.mcp_workspace`.
- `list_files` is only called by the old local copy and its tests.
- Nothing imports the file-size names from the `mcp_coder.checks` package.
- `check_path_within` resolves a relative path against the project root, so the allowlist path check works as planned.
- The docs test only checks that flags named in the docs exist in the parser, so adding the two new flags in steps 2–3 doesn't break it before step 4 updates the docs.
- The hardcoded `.large-files-allowlist` in step 4 matches the current file. `check_file_size` shows `docs/cli-reference.md` at 709 lines, marked removable.

**Decisions**:

dismiss

**Changes**:

dismiss
