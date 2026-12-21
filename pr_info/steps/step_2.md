# Step 2 — Skills: drop the old watcher, use the build tools

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Edit only the two skill files named here; don't touch the rest of their text.
> Run the project's checks, then make one commit.

## TDD note

Markdown only; no tests. Existing tests that read the skills' frontmatter
(e.g. `allowed-tools` parsing) must stay green.

## WHERE / WHAT

### `.claude/skills/jenkins_watch/SKILL.md`

1. **Frontmatter `allowed-tools`:** remove `- "Bash(tools/jenkins_watch.sh *)"`;
   add, after `- "Bash(mcp-coder watch *)"`:
   ```yaml
     - "Bash(tools/jenkins_builds.sh *)"
     - "Bash(tools/jenkins_download_log.sh *)"
   ```
2. **Rules → Run folder:** "Pass it as `--log-dir` to every watcher command that saves
   logs (the watch, `--watch-only`, `--inspect`)" → "… (the watch and `--watch-only`)".
3. **Step 1.3:** delete the whole `**Fallback** (only in the mcp-coder repository, until #1878): …`
   paragraph.
4. **Step 3, "More logs" bullet:** replace it with:
   > - More logs (only in the mcp-coder repository; the `tools/` commands exist only there):
   >   `tools/jenkins_builds.sh --name-pattern " - #<N> - "` lists the issue's builds, newest
   >   first; the job path is the FOLDER and JOB columns joined by `/`.
   >   `tools/jenkins_download_log.sh <job path> <build> <run folder>/jenkins_log_<build>.txt`
   >   saves one build's log; then search the file with `search_files` (errors, `Traceback`,
   >   `Successfully updated issue`) or hand its path to the analysis subagent.
5. **Step 2 table, `unresolved <n>` row:** replace its second and third sentences, i.e.
   from "`tools/jenkins_watch.sh --inspect …`" to the end of the cell, with:
   > Get each build's log with `tools/jenkins_download_log.sh` (step 3, "More logs"; only in
   > the mcp-coder repository), with the job path from the `unresolved` line, until #1969 prints
   > the log blocks itself. The `unstable` rule above (a warning only if the label moved on)
   > applies, so each `unstable` finding needs that log before the rule can drop it.

### `.claude/skills/epic_run/SKILL.md`

1. **Frontmatter `allowed-tools`:** remove `- "Bash(tools/jenkins_watch.sh *)"`.
2. **"Watching", epic-mode bullet:** remove "; the fallback is there too" from
   "(`/jenkins_watch` step 1, with its Monitor on `mcp-coder watch --follow`; the fallback is there too)".

## ALGORITHM

```
apply the edits above
search .claude/ for jenkins_watch(_follow)?\.(sh|py|bat)|--inspect|Fallback|#1878
    → hits only in .claude/settings.local.json (protected; the user edits it after merge)
run the project's checks
```

## DATA

None.

## Commit

`docs(skills): point jenkins_watch at jenkins_builds / jenkins_download_log`
