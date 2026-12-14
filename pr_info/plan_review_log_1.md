# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_4.md:41` — medium — "Drop … Dirty Folder Protection" deletes the only "any output from `git status --porcelain`" line, which is the definition fix 2 (`step_4.md:49`) is meant to replace with a Session States link. The moved Restart verification step 2c still has "Check repo dirty (git status --porcelain)", and no fix covers it, so the outdated dirty definition stays in the doc. Fix 2 should say it applies to step 2c.
`pr_info/steps/step_4.md:25` — low — No target subsection holds the docstring's "Session Lifecycle Rules" block (the human_action line, the eligible list, the "Ineligible" line). So fix 3's replacement link and its one-line rule (`step_4.md:52`) have nowhere to go, and the human_action line is neither placed nor dropped.
`pr_info/steps/step_3.md:68` — low — No synthetic case shows that the exceptions apply only to their own file. Missing: `try:` in `mcp_coder/pkg/__init__.py` → False, and `def __getattr__` in `mcp_coder/pkg/__init__.py` → False. A checker that ignored `rel_path` and allowed `try` and `__getattr__` in every file would still pass the current table.

**Decisions**:

tasks

- In pr_info/steps/step_4.md, extend fix 2 (around line 49) so the Session States link also replaces the outdated dirty definition "Check repo dirty (git status --porcelain)" in the moved Restart verification step 2c. Dropping Dirty Folder Protection (line 41) must leave no outdated dirty definition in the doc.
- In pr_info/steps/step_4.md, decide where the docstring's "Session Lifecycle Rules" block goes: the human_action line, the eligible list and the "Ineligible" line. Either name the target subsection that receives fix 3's replacement link and one-line rule (around line 52) and the human_action line, or say explicitly that each part is dropped.
- In pr_info/steps/step_3.md, add synthetic cases to the table near line 68 that show each exception applies only to its own file: `try:` in `mcp_coder/pkg/__init__.py` → False, and `def __getattr__` in `mcp_coder/pkg/__init__.py` → False.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
