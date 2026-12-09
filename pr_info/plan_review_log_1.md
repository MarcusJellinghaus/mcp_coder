# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

`pr_info/steps/step_2.md:109` — medium — The plan only says to undo `move_symbol`'s module-qualified rewrites (`module.func(...)`, `import … as module`) in `core.py`. The epic says the tool also rewrites the tests that import a moved name: `test_phase_lines.py`, `test_cleanup.py`, `test_summary.py`, `test_prerequisites.py` and the function-local imports in `test_create_pr_integration.py`. Step 4 lists the imports these files should end up with, but never says to change rewritten call sites in test bodies back to plain names.
`pr_info/steps/step_2.md:164` — low — The leftover-target search only matches literal `create_pr\.core\.` strings. It misses f-string patches such as `f"{_CORE}.prompt_llm"` in `test_phase_lines.py`, and the manual check at line 167 only covers `get_current_branch_name` / `detect_base_branch`. Add a second search for `_CORE\}\.` with the same name list, restricted to `tests/workflows/create_pr/test_phase_lines.py`.
`pr_info/steps/step_2.md:147` — low — "Import `check_prerequisites` from `.prerequisites`" reads as a relative import, but test imports must be absolute. Spell it out as `mcp_coder.workflows.create_pr.prerequisites` / `.summary`.
`pr_info/steps/summary.md:91` — low — "Steps 1 and 2 are independent" contradicts the precondition in `step_2.md:12`, which needs Step 1 committed. Step 2 depends on Step 1.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 109), extend the instruction for undoing move_symbol's module-qualified rewrites to cover the test files that import a moved name: test_phase_lines.py, test_cleanup.py, test_summary.py, test_prerequisites.py, and the function-local imports in test_create_pr_integration.py. State that rewritten call sites in test bodies (e.g. `module.func(...)`) must go back to plain names, matching the imports listed in Step 4.
- In pr_info/steps/step_2.md (around line 164), add a second leftover-target search for `_CORE\}\.` with the same name list as the existing `create_pr\.core\.` search, limited to tests/workflows/create_pr/test_phase_lines.py, so that f-string patches like `f"{_CORE}.prompt_llm"` are caught.
- In pr_info/steps/summary.md (around line 91), replace 'Steps 1 and 2 are independent' with a statement that Step 2 depends on Step 1 being committed, matching the precondition in step_2.md:12.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-09

**Findings**:

`pr_info/steps/step_2.md:148` — low — "Import `check_prerequisites` from `.prerequisites` and `generate_pr_summary` from `.summary`" can be read as a relative import, but test imports must be absolute. Write the full paths: `mcp_coder.workflows.create_pr.prerequisites` and `mcp_coder.workflows.create_pr.summary`. This was flagged in round 1 and is still unfixed.
`pr_info/steps/step_2.md:112` — low — In `core.py` the `# Re-export parse_pr_summary …` comment sits between `clean_profiler_output` and `check_prerequisites` (core.py:146-147). So the cleanup-trio `move_symbol` call might carry it into `cleanup.py` as a trailing comment, not only into `prerequisites.py`. The restore instruction only covers `prerequisites.py`; it should cover any new module.

**Decisions**:

dismiss

**Changes**:

dismiss
