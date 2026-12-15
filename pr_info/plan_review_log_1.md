# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

`pr_info/steps/step_1.md:50` — medium — The plan ports the follower's code "unchanged" ("same ctypes code", `_retry` / `save_cursor` "unchanged"). `pyproject.toml:425` relaxes `PLC0415` and `DOC201` only for `tools/**`, so the copy in `src/mcp_coder/utils/` fails ruff on two counts. First, the function-local `import ctypes` / `from ctypes import wintypes` trips `PLC0415`, and "Windows-only" is not one of the allowed noqa reasons. Second, the docstrings of `make_parent_alive`, `_retry` and `follow` have no `Returns:` section (`DOC201`). The step should name the fix: imports under a module-level `if sys.platform == "win32":` and Returns sections added.

`pr_info/steps/step_3.md:41` — medium — The plan lets the skill's repo argument be a section name, `owner/repo` or omitted (`step_3.md:31-34`). The Fallback line reuses "the same options" with `tools/jenkins_watch.sh`, and "More logs" keeps `tools/jenkins_watch.sh --list --issue <N> --repo <repo>`. The old watcher's `--repo` takes only a coordinator section name (`jenkins_tools/watch_cli.py:91-93`), and without `--repo` it does no GitHub check. The step should say that the fallback and `--list` / `--inspect` need the section name.

`pr_info/steps/step_4.md:29` — medium — The `epic_run/SKILL.md` changes leave out the "Waiting pickup label" stop (`.claude/skills/epic_run/SKILL.md:145`, "an `EVENT: waiting` line with no running builds"). That stop follows the old "both 0" rule, which WX-14 changes to "`nothing running or queued` → stop". Without the edit, `SKILL.md` and the rewritten `watch_list_mode.md` row disagree.

`pr_info/steps/step_3.md:79` — low — The plan drops "exit 3 with `Error: …`" (WX-29) only from step 2. The same ending is also named in step 1.3's `--since` paragraph (`.claude/skills/jenkins_watch/SKILL.md:39`, "exit 3 `Error:`, a crash"), and the step's Acceptance check would not catch it.

`pr_info/steps/step_4.md:43` — low — Dropping the "of C" text removes the last use of `coordinator.executor_capacity` in the skill. `epic_run/SKILL.md` "Start" (lines 34-35) still reads that value and warns about it. The step should either drop that read or say why it stays.

`pr_info/steps/step_5.md:60` — low — The Acceptance expects `jenkins_watch_follow` hits in "the two skills' fallback lines". `step_4.md:81` requires no `jenkins_watch_follow` anywhere in the `epic_run` files, so only `jenkins_watch/SKILL.md` can hit. The two acceptance checks contradict each other.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 50), stop saying the follower code is ported unchanged. State that the copy in src/mcp_coder/utils/ must pass ruff without the tools/** relaxations: move `import ctypes` / `from ctypes import wintypes` to module level under `if sys.platform == "win32":` (PLC0415), and add a `Returns:` section to the docstrings of `make_parent_alive`, `_retry` and `follow` (DOC201).
- In pr_info/steps/step_3.md (around lines 31-41 and the 'More logs' text), state that the fallback `tools/jenkins_watch.sh` and its `--list` / `--inspect` calls accept only a coordinator section name for `--repo`, and do no GitHub check without it. Say how the skill gets the section name when the user gave `owner/repo` or no repo, or that the fallback needs the section name.
- In pr_info/steps/step_4.md (around line 29), add an edit to the 'Waiting pickup label' stop in .claude/skills/epic_run/SKILL.md (~line 145): replace the 'EVENT: waiting with no running builds' / 'both 0' condition with the WX-14 rule '`nothing running or queued` → stop', so it matches the rewritten watch_list_mode.md row.
- In pr_info/steps/step_3.md (around line 79), extend the WX-29 removal of 'exit 3 with `Error: …`' to the `--since` paragraph in .claude/skills/jenkins_watch/SKILL.md (~line 39, 'exit 3 `Error:`, a crash'). Add an Acceptance check that no 'exit 3' / '`Error:`' ending remains in the skill.
- In pr_info/steps/step_4.md (around line 43), handle the now-unused `coordinator.executor_capacity` read in the 'Start' section of epic_run/SKILL.md (lines 34-35): drop the read and its warning, or say why they stay.
- Make the acceptance checks in pr_info/steps/step_5.md:60 and step_4.md:81 agree: change step 5 so it expects `jenkins_watch_follow` hits only in jenkins_watch/SKILL.md's fallback line, not in both skills.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

`pr_info/steps/step_3.md:44` — medium — The step tells the implementer to write "takes only a coordinator section name for `--repo` (`jenkins_tools/watch_cli.py`)" into `.claude/skills/jenkins_watch/SKILL.md`. That file is deployed, and `tests/cli/commands/test_init_deployed_neutral.py` rejects any `.py` suffix in a deployed skill body. The step's own constraint at lines 17-20 forbids the same thing. Keep that source reference in the plan only and leave it out of the skill text.

`pr_info/steps/step_5.md:61` — low — The acceptance check `search_files(pattern="jenkins_watch_follow", glob="**/*.md")` will also hit `pr_info/steps/*.md` and `pr_info/plan_review_log_1.md`, which name `jenkins_watch_follow` many times. So "hits only internal.md, design-concept.md, tool-inventory.md and the fallback line" cannot hold as written. Exclude `pr_info/` from the check, or list those files as expected hits.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 44), take the `jenkins_watch_tools/watch_cli.py` source reference out of the text the implementer writes into .claude/skills/jenkins_watch/SKILL.md. The skill text should only say that `--repo` takes a coordinator section name. Keep the `.py` reference in the plan's own notes, so the deployed skill body has no `.py` suffix (test_init_deployed_neutral.py and the step's lines 17-20 forbid it).
- In pr_info/steps/step_5.md (around line 61), scope the `jenkins_watch_follow` acceptance search so it excludes `pr_info/`: use a glob that leaves out `pr_info/**`, or list the pr_info files as expected hits. The 'hits only internal.md, design-concept.md, tool-inventory.md and the fallback line' check must be able to pass.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

Review only (no task list given); no plan files were changed.

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
