# Step 5 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
Steps 1–4 are done. Update existing docs only; no new files. Run the full unit suite once
(unit marker filter from CLAUDE.md), plus ruff and mypy. One commit.

## WHERE / WHAT

- `docs/cli-reference.md` ("gh-tool merge-pr"): usage
  `mcp-coder gh-tool merge-pr ISSUE_NUMBER [--project-dir PATH | --repo REPO]`; one sentence:
  `--repo` takes a `[coordinator.repos.<name>]` section name or `owner/repo` and merges
  without a checkout. Keep the pointer to config.md for checks, exit codes and tokens.
- `docs/configuration/config.md` (merge-pr paragraph, ~line 690):
  - how it finds the PR: checkout → remote branches; `--repo` → open PRs through the API,
    same branch pattern and same-owner filter;
  - with `--repo`, any GitHub API error in the PR lookup — including 401/403 auth and
    rate-limit errors — ends as `refused: no-pr` (not exit 2); auth and rate-limit errors
    in the later gate and merge steps stay exit 2;
  - exit 2 list: add unknown `--repo` (log line `No coordinator section matches --repo …`
    listing the sections) and `--repo` with `--project-dir`; "branch listing failed"
    applies to a checkout only.
- `docs/repository-setup/agent-permissions.md`:
  - `epic-run-operator` row: `Bash` (merge-pr only, optionally with `--repo`);
  - "Script hook" paragraph: the three regexes from step 3; `\1` is the **issue** number;
    the repo parts are in the log name.
- `docs/repository-setup/README.md` (`epic-run-operator.md` row),
  `docs/repository-setup/claude-permissions/design-concept.md`,
  `docs/repository-setup/claude-permissions/tool-inventory.md`: replace the copied
  `merge-pr <N>` / `.scratch/merge_pr_<N>.log` shape with words — "exactly `merge-pr <N>`,
  optionally with `--repo`, redirected to its log file" — and link
  `agent-permissions.md` for the patterns.
- `docs/repository-setup/github.md`: under the permissions table, one short paragraph —
  for `/epic_run` merges in sibling repos (`merge-pr --repo`) the token must cover each
  of those repos with the same permissions (Contents write, Pull requests write, Actions
  read, Code scanning alerts read, Workflows write if conditional); without Code scanning
  read there, the merge runs without the alert gate (warning only).
- `.claude/CLAUDE.md` ("Privileged agents"): "`Bash` (only `mcp-coder gh-tool merge-pr <N>`,
  optionally with `--repo`, redirected to its log file)".

## HOW / ALGORITHM / DATA

No code. Docs state behaviour, not history (no "now", no issue numbers in the text).
