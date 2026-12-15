# Step 3 — `/jenkins_watch` skill calls `mcp-coder watch`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Steps 1–2 (`mcp-coder watch --follow`) are done. Rewrite the watcher parts of
`.claude/skills/jenkins_watch/SKILL.md` to call `mcp-coder watch …` and
`mcp-coder watch --follow …`, and make its texts match the contract
(`docs/hub/watch-contract.md`, sections "Options", "Line formats", "Exit codes" and the WX list —
read them; they are the source, not only the list below). Text only, no code. One commit.

## WHERE

`.claude/skills/jenkins_watch/SKILL.md` (deployed to other repos by `mcp-coder init`, so every
`tools/` reference is marked "mcp_coder repository only").

Constraint: `tests/cli/commands/test_init_deployed_neutral.py` rejects Python terms in the body of
deployed skills (`python`, `.py` suffixes, `pytest`, …; frontmatter not checked). Name the follower
module as `mcp_coder.utils.watch_follow`, never `watch_follow.py`, `jenkins_watch_follow.py` or
`python.exe`.

## WHAT — changes

Frontmatter:
- `argument-hint`: `"[issue number] [repo: section name or owner/repo, default from the git remote] [--since <minutes|HH:MM[:SS]>]"`.
- `allowed-tools`: replace the two launcher entries by `"Bash(mcp-coder watch *)"` and keep
  `"Bash(tools/jenkins_watch.sh *)"` (fallback, `--list` / `--inspect`). Rest unchanged.

Intro / Arguments:
- The watcher is `mcp-coder watch` (installed tool env); the Monitor runs `mcp-coder watch --follow`.
- No repo argument → omit `--repo`: `mcp-coder watch` takes the repo from the git remote. Needs a
  `[coordinator.repos.<x>]` section with `repo_url` and `executor_job_path` for that repo and a
  configured Jenkins in the user config; otherwise exit 2 (config) / 3 (Jenkins).
- `--repo` accepts a section name or `owner/repo`.

Step 1.3 commands:
```bash
mcp-coder watch --issue <N> [--repo <repo>] --log-dir <run folder> --output <run folder>/watch_<n>.out
mcp-coder watch --since <value> --log-dir <run folder> --output <run folder>/watch_<n>.out   # all builds
```
Add a **Fallback** line (mcp_coder repository only): the same options with `tools/jenkins_watch.sh`
(old watcher) and `tools/jenkins_watch_follow.sh <file>` as the Monitor, until #1878. A stale
project `.venv` matters only for that fallback; `mcp-coder watch` runs from the installed tool env.
State in the skill: `tools/jenkins_watch.sh` (the fallback and its `--list` / `--inspect`) takes
only a coordinator section name for `--repo`, and without `--repo` it does no GitHub check.
(Plan note, not skill text: the source is `src/mcp_coder/jenkins_tools/watch_cli.py`; the skill
names no file with that suffix, see the constraint above.) So the fallback and `--list` / `--inspect` always pass
`--repo <section name>`: the repo argument when it is a section name; when the user gave
`owner/repo` or no repo, ask the user for the section name before running them.

Step 1.4 Monitor: command `mcp-coder watch --follow <run folder>/watch_<n>.out`, `timeout_ms`
1800000; the follower's `IDLE_LIMIT_SECONDS` (35 min) now lives in `mcp_coder.utils.watch_follow`;
keep "change both together". Note: the follower starts in about 5 s; the cursor loses no line.

Step 1.5 (exit 2): keep matching `--output: … exists` in stderr. Add: `--output` is the last start
check (after the token, config and Jenkins checks), so an exit 2 can also be no token, a config
problem, an entry not in the issue cache, or an old tool env.

Start-check / label-rule paragraph:
- Drop: "without a working GitHub check it prints a `note:` line and watches the logs only"; a
  missing token or section is exit 2 at start (WX-11, WX-12, WX-33). A failing GitHub read prints
  `GitHub check failed: <error>; watching the builds only` and the watch goes on (WX-32).
- Drop the 10-min quiet limit for `--issues` entries without a section (WX-10, WX-23); keep it for
  `status-10` (`your-turn`).
- The `waiting:` line text: `waiting: nothing running or queued`, `waiting: executors busy <b>/<l>[; queue: <n>]`,
  `waiting: queue: <n>` (WX-13).

Defaults paragraph:
- Drop "list the builds every 15 s (`--interval`)" (dropped option, WX-25). Keep `--idle 20`,
  `--stall 60`, `--report 120`, the 5-min Jenkins window.
- Logs: only failed builds are saved and scanned, a stalled build saves its 20-line tail
  (`  log: <path> (last 20 lines, not scanned)`); success / heartbeat / start-check builds get no
  log (WX-24, WX-28).

Monitor notices table:
- Add to the "Follower non-zero exit" row: exit 2 with `unrecognized arguments: --follow` (or
  `invalid choice: 'watch'`) → the installed mcp-coder is too old: tell the user to update it
  (`mcp-coder install <tool env> --source git`, or their usual update); don't re-arm.
- Watcher exit 2 row: as step 1.5.

Step 2:
- Stderr-only endings: exit 2 (token, config, not in the issue cache — the latter after
  `watch_<n>.out` has `label:` lines; old tool env: `invalid choice` / `unrecognized arguments` →
  update the installed mcp-coder), exit 3 "Jenkins not configured", and a crash:
  `mcp-coder watch: crashed: <exc>`, exit 1, no traceback. Drop "a traceback" and "exit 3 with
  `Error: …`" (WX-29: a first-listing error now ends `RESULT: jenkins-error`). Drop the same ending
  from step 1.3's `--since` paragraph too ("A run that ends without a `RESULT:` line (exit 3
  `Error:`, a crash)" → "(a crash, or a start-check error)").
- `stuck` row: drop the no-reason variant (WX-10).
- `unresolved` row: unchanged; `--inspect … --job <job_path>` stays on `tools/jenkins_watch.sh`
  (mcp_coder repository only), job path from the `unresolved …` line.

Step 3 "More logs": `tools/jenkins_watch.sh --list` / `--inspect` stay (mcp_coder repository only,
not part of `mcp-coder watch`; #1878 moves them). `--list --issue <N> --repo <section name>`: the
section name as in the Fallback line (ask the user when the repo argument was `owner/repo` or
missing).

## Acceptance

- `search_files(pattern="jenkins_watch_follow", glob=".claude/skills/jenkins_watch/SKILL.md")`
  hits only the fallback line.
- No `--interval`, no `not watched`, no `watching the logs only` left in the file.
- No `exit 3` ending with `` `Error:` `` left in the file:
  `search_files(pattern="exit 3[^|]*Error:", glob=".claude/skills/jenkins_watch/SKILL.md")` → no hit.
