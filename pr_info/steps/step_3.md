# Step 3 — Skill, docstring, wrappers and docs

See [summary.md](./summary.md) for the overall design. Steps 1–2 provide `--since`,
`RESULT: unresolved <n>` and the `; listed HH:MM:SS` suffix.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). Implement only
> this step: text changes, no code logic. Run pylint, pytest (fast unit tests) and mypy as
> described in `.claude/CLAUDE.md`; all must pass. After extending the module docstring of
> `tools/jenkins_watch.py`, run `check_file_size`: the file must stay at or below 600
> lines (shorten the new docstring text if it doesn't). Format, then make one commit.

## WHERE

- `tools/jenkins_watch.py`: module docstring only
- `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat`: the usage comment line
- `.claude/skills/jenkins_watch/SKILL.md`
- `docs/repository-setup/internal.md`: the `tools/jenkins_watch.py` row
- `docs/processes-prompts/claude_cheat_sheet.md`: the `/jenkins_watch` row

## WHAT

**Module docstring** (`tools/jenkins_watch.py`):
- One short paragraph: `--since` (all builds only) looks back once instead of the initial
  check. It covers each issue's newest build in the window: a bad status or a failure
  label → `unresolved`; otherwise the watch continues, and builds that were still running
  are reported when they finish.
- Results list: `RESULT: unresolved <n>  issues whose newest build in the --since window failed`.
- One sentence: without `--issue`, every `RESULT:` line ends with `; listed HH:MM:SS` (the
  last successful listing); `unresolved`, `problem`, `stalled`, `heartbeat` and
  `jenkins-error` name no build; `your-turn` names one, `idle` names the newest.
- Usage: `[--since MINUTES|HH:MM[:SS]]` on the watch line (all builds only).

**Wrappers**: add `[--since MINUTES|HH:MM[:SS]]` to the usage comment in both files.

**SKILL.md**:
- `argument-hint` and **Arguments**: `--since <minutes|HH:MM[:SS]>` (all builds: first
  report unresolved failures from that window).
- Step 1 (start), all builds: `tools/jenkins_watch.sh --since <value> … --log-dir <run folder>`
  (keep #1519's `--output` and follower flow). Use `--since` from the arguments on the
  first start.
- Restart rule, all builds: **every** restart passes `--since <listed>`, using the `listed`
  time of the run that just ended. That covers `heartbeat`, `idle`, a dropped `unstable`,
  and the restart after a fix or an analysis; no `--watch-only` is needed. Builds still
  running at the listing are caught when they finish, and a reported build ended before
  `listed`, so it isn't reported again. Issue-mode restarts are unchanged.
- Results table, new row `unresolved <n>`: list the issues from the `unresolved …` lines,
  then analyse each or ask the user which. `--inspect <build> --job <job_path>`, using the
  job path from the report line, gets the log. The existing `unstable` rule ("a warning
  only if the label moved on") applies, so each `unstable` finding needs that `--inspect`
  before the rule can drop it.
- Mention once: a watch that ends without a `RESULT:` line (exit 3 `Error:`, a crash) has
  no `listed` → no automatic restart; report it as before.

**internal.md**: add `unresolved` to the listed `RESULT:` values; add `--since` next to the
`--list` / `--inspect` modes.

**claude_cheat_sheet.md**: usage `/jenkins_watch [issue] [repo] [--since <minutes|HH:MM>]`;
the description adds "or finds unresolved failures from a time window".

## HOW / ALGORITHM / DATA

Text only. Keep the existing wording style. Keep #1513's and #1519's additions in these
files intact.
