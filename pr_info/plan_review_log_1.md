# review-plan review log 1

## Round 1 — 2026-12-04

**Findings**:

Review of the #1350 plan is complete. I found two findings; I did not edit any plan files.

pr_info/steps/step_1.md:80 — medium — The new "Shim boundary" paragraph opens by saying `mcp_workspace` is reached only through `mcp_workspace_git` and `mcp_workspace_github`. Two sentences later it says `ignore_imports` lists the allowed importers, and that list has four entries: `mcp_coder.mcp_workspace` and `mcp_coder.checks.branch_status` too. The paragraph contradicts itself and is wrong about the contract. Name all four importers, or limit the first sentence to `git_operations`/`github_operations`. step_2.md:76 repeats the same opening sentence when it adds `gh`.
pr_info/steps/step_2.md:97 — low — Check 2 runs `tools/forbidden_calls_check.bat`/`.sh`, which needs Bash. A headless implementer may not be allowed to use Bash, and the step's Precondition `search_files` (pattern `\[\s*"gh"`) already shows `src/` has zero hits. Make this check optional, or rely on the precondition.

**Decisions**:

tasks

- In pr_info/steps/step_1.md around line 80, rewrite the opening sentence of the "Shim boundary" paragraph so it matches the contract: either name all four allowed importers listed in `ignore_imports` (`mcp_coder.utils.git_operations` / `mcp_workspace_git`, `mcp_coder.utils.github_operations` / `mcp_workspace_github`, `mcp_coder.mcp_workspace`, `mcp_coder.checks.branch_status`), or limit the sentence to the `git_operations`/`github_operations` shims and state that the full list is in `ignore_imports`. Apply the same correction to the matching opening sentence in pr_info/steps/step_2.md around line 76, where `gh` is added.

**Changes**:

applied
applied
