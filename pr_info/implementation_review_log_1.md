# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

`.claude/skills/jenkins_watch/SKILL.md:39` — medium — The fallback paragraph says "the fallback and `--list` / `--inspect` always pass `--repo <section name>`" and tells the agent to ask the user for a section name before running them. Old-watcher `--inspect` runs without `--issue`, and `jenkins_tools/watch_cli.py:161` rejects `--repo` unless `--issue`, `--issues` or `--epic` is also given ("--repo needs --issue, --issues or --epic", exit 2). An agent following this rule literally gets exit 2 from every `--inspect` (`unresolved` row, step 3). The rule should cover only the fallback watch and `--list`, not `--inspect`.

**Decisions**:

tasks

- In .claude/skills/jenkins_watch/SKILL.md around line 39, narrow the rule that the fallback and `--list` / `--inspect` always pass `--repo <section name>`: it should apply only to the fallback watch and `--list`. State that `--inspect` (run without `--issue`) must not get `--repo`, because `jenkins_tools/watch_cli.py:161` rejects `--repo` without `--issue`/`--issues`/`--epic` and exits with code 2. Also check that the `unresolved` row / step 3 instructions don't tell the agent to pass `--repo` to `--inspect`.

**Changes**:

applied
applied

## Round 2 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
