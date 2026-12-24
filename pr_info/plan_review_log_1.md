# review-plan review log 1

## Round 1 — 2026-12-24

**Findings**:

pr_info/steps/step_7.md:16 — medium — `## Using mcp-coder.toml` goes "after `pyproject.toml` → Key Sections" in `python.md`. That puts a new `##` heading inside the `pyproject.toml` section, so the existing `### Prompt Configuration` (python.md:33) falls under the new heading. It also contradicts step 4, which adds `## Source Layout` after the whole `pyproject.toml` section. Place it after `### Prompt Configuration` or after Source Layout / Dev Packages.
pr_info/steps/step_2.md:61 — low — Root `README.md` item 3 is covered, but README.md:29 also names only `.mcp.json` ("configured per repository in `.mcp.json`"), and the issue lists the root README among the places that mention only `.mcp.json`. Add that line to the step or state that it stays unchanged.
pr_info/steps/step_12.md:13 — low — This step changes one sentence in the `repo.md` "`.gitignore` Entries" section, which step 2 already edits. Steps 11 and 12 are each one-line changes, so merge step 12 into step 2 (and step 11 into step 9, same file `claude-code.md`), as planning_principles' "merge tiny steps" asks.
pr_info/steps/summary.md:54 — low — The files table lists `docs/repository-setup/python.md` for steps 4, 5 and 7 only. Step 6 edits it too (pr_info/steps/step_6.md:17 turns "use mcp-coder with checks off" into a link).
pr_info/steps/step_9.md:21 — low — The `claude-code.md` "Launcher Scripts" text next to the new `.sh` launchers ("Both check the tool env for `mcp-workspace.exe` and `mcp-tools-py.exe`", claude-code.md:196) and the Environment Variables `%CD%` value (claude-code.md:137) stay Windows-only. Say they describe the Windows form, or give the POSIX equivalents.

**Decisions**:

tasks

- In pr_info/steps/step_7.md:16, place the new `## Using mcp-coder.toml` section in python.md after the whole `pyproject.toml` section, after `### Prompt Configuration`, so that subsection stays under `pyproject.toml`. Order it relative to step 4's `## Source Layout` (and Dev Packages) so the two steps don't conflict, and state that order in the step.
- In pr_info/steps/step_2.md, add the root README.md:29 line ('configured per repository in `.mcp.json`') to the edits so it also names the other MCP config files the issue lists.
- Merge step 12's one-sentence repo.md `.gitignore` Entries change into step 2, and step 11's one-line claude-code.md change into step 9. Delete step_11.md and step_12.md, renumber any later steps, and update summary.md to match.
- In pr_info/steps/summary.md:54, add step 6 to the steps listed for docs/repository-setup/python.md.
- In pr_info/steps/step_9.md, also update the claude-code.md Launcher Scripts sentence ('Both check the tool env for `mcp-workspace.exe` and `mcp-tools-py.exe`', claude-code.md:196) and the Environment Variables `%CD%` value (claude-code.md:137). Either mark them as the Windows form or add the POSIX equivalents (binaries without `.exe`, `$PWD`).

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-24

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
