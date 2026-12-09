# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

`pr_info/steps/step_1.md:14` — low — The test-side edits (B–E) are applied before `move_symbol` (A). The dry run in A can then no longer show how rope would rewrite `test_verify_mcp_edit_smoke.py` and `test_verify_file_access_section.py`, and rope runs against an import of a module that does not exist yet. Run the move first, then do B–E as fix-ups. It is still one commit.
`pr_info/steps/step_1.md:76` — low — This departs from the issue's Decisions table, which lists the `# prompt_llm returns OK for test prompt…` comment as a stale name to replace. The plan leaves it unchanged with no replacement. After the move, the smoke test's `prompt_llm` is the conftest mock, not `mock_prompt_llm`. Either change the name in the comment or state that the issue's decision is a no-op here.
`pr_info/steps/step_4.md:5` — low — The step limits edits to "imports and the two module docstrings". That leaves the `# Exit code matrix tests` banner (`test_verify_exit_codes.py:116-118`) behind, above the `_compute_exit_code` classes. Allow moving it with `_MOCK_LLM_RESPONSE`/`TestExitCodeMatrix`, or removing it; `refactoring_principles.md` permits removing comments left with nothing under them.
`pr_info/steps/step_5.md:5` — low — The edit limit leaves the stale banner `# Rendering and orchestration` (`test_verify_jenkins.py:523`) above `TestJenkinsRendering` once the orchestration tests move. Allow the name-only edit to `# Rendering`, which counts as a stale name in a comment.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 14), reorder the step so the `move_symbol` refactoring (A) runs first, dry run included, and the test-side edits (B–E) follow as fix-ups after rope has rewritten the imports. Keep everything in a single commit.
- In pr_info/steps/step_1.md (around line 76), follow the issue's Decisions table: replace the stale name in the `# prompt_llm returns OK for test prompt…` comment in the smoke test so that after the move it names the conftest mock that actually supplies `prompt_llm`, not `mock_prompt_llm`. Do not leave the comment unchanged.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
