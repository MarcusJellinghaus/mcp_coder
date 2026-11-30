# Step 7 — Docs, skill and module docstring

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`). Implement only
> this step: documentation, the skill and the watcher's module docstring. No behaviour
> change. Run pylint, pytest (fast unit tests) and mypy as described in `.claude/CLAUDE.md`;
> all must pass. Format, then make one commit.

## WHERE / WHAT

- `tools/jenkins_watch.py` module docstring:
  - result list adds `your-turn <label>`, `done <label or closed>`, `stuck <label>`
    (one line each), all exit 0;
  - short label rule (order: closed, ignore label, merged, several labels, pickup/busy and
    `bots_follow_up` keep watching, anything else `your-turn`), GitHub read with
    `--issue --repo`, the 10-min coordinator timer, `next:` line, all-builds mode;
  - drop "the script itself uses only the standard library besides that"; mention
    `tools/jenkins_watch_labels.py`.
- `tools/jenkins_watch_labels.py` module docstring: what each part is for (log scan, label
  rule from labels.json, GitHub read).
- `.claude/skills/jenkins_watch/SKILL.md`:
  - Step 1: after your part (plan approved, review done, retry label set), start with
    `--watch-only`.
  - Result table, new rows: `your-turn` → `github_issue_view` with comments; report the
    label, the failure comment and the `next:` commands. `done` → report, clean up (step 5).
    `stuck` → report; suggest checking the coordinator job.
  - `idle` row: follows the label rule (pickup/busy without `blocked` / `wait` → restart;
    otherwise report).
  - `unstable` row: label moved on as expected → mention it; with a `bot_pickup` /
    `bot_busy` label restart with `--watch-only` (otherwise the same build is reported again).
  - Exit code sentence: new results exit 0.
- `docs/repository-setup/internal.md` (jenkins_watch row): `RESULT:` values
  `your-turn, done, stuck, problem, stalled, idle, heartbeat, jenkins-error`; mention the
  helper module.
- `docs/repository-setup/claude-permissions/tool-inventory.md` (`tools/jenkins_watch.sh`
  row): "Jenkins read, GitHub issue reads via the shared issue cache, no MCP tool; writes
  only its `.scratch/` run folder and the shared issue cache".
- `docs/processes-prompts/claude_cheat_sheet.md`: "fails, stalls or goes idle" → "fails,
  stalls, goes idle, or it's your turn / the issue is done".
- `docs/repository-setup/claude-permissions/design-concept.md`: no change (no jenkins_watch
  description there; the allow-list entry stays valid).

## HOW

Run `mcp__mcp-tools-py__run_format_code`; markdown links unchanged.
