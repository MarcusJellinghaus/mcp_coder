# Step 4 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Steps 1–3 are done. Docs only; keep the existing style (short sentences, no filler). One commit.

## WHERE

- `docs/cli-details.md` — `## verify`
- `docs/configuration/config.md` — `### [coordinator.repos.*]`

## WHAT

`docs/cli-details.md`:
- In the section list paragraph, add `COORDINATOR` before `JENKINS`: one row for the
  checkout (matched by its `origin` remote) and one per reference project of the
  mcp-workspace server in `.mcp.json`; `[OK] section <name>` or
  `[WARN] no [coordinator.repos.*] section for <owner/repo>: not watched, merged or dispatched`.
  Omitted when the config has no `[coordinator.repos.*]` sections. Matching is by
  `owner/repo`, case-insensitive, host ignored (as `watch`).
- In the `[WARN]`, exit-unaffected paragraph, add the COORDINATOR warning.
- One sentence: the sample sections written by `mcp-coder init` count as sections, so the
  warnings appear until those sections are edited to real repos.

`docs/configuration/config.md`, `[coordinator.repos.*]` intro:
- The sections are the list of repos mcp-coder manages; also used by the hub, `watch`,
  `/epic_run` and `merge-pr`.
- `coordinator --all` dispatches for every repo with a section, and `vscodeclaude launch`
  picks up every such repo.
- A section needs `repo_url`, `executor_job_path` and `github_credentials_id`; one
  incomplete section stops `coordinator --all` for every repo.
- `mcp-coder verify` warns in COORDINATOR about the checkout and reference projects
  without a section (link to `../cli-details.md#verify`).

## HOW / ALGORITHM / DATA

n/a (documentation).

## TESTS

None. Slow / integration tests: none.
