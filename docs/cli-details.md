# CLI command details

Details that don't fit the [CLI Reference](cli-reference.md).

## init

`--just-skills` deploys only the bundled resources (all three sets, despite the name) and skips config creation.

**Existing files:** default `init` never overwrites them (`Skipped (exists)`). To refresh them after upgrading mcp-coder, use `--update`:

- Overwrites files that differ from the bundled copy; line endings are ignored when comparing, and an overwritten file keeps its line endings. Never deletes.
- Prints one line per file — `added`, `overwritten`, `unchanged`, `not in source` (in the target's `skills/`, `knowledge_base/` or `agents/` but not deployed) or `skipped (not UTF-8)` (target file left alone) — then a summary line with the counts, the source path and the mcp-coder version.
- Review the result with `git diff` and restore deliberate local changes.
- Update the mcp-coder tool env first: the refresh deploys the installed version's copy.

`--dry-run` (requires `--update`) prints the same report and writes nothing: no `.claude/` files, `.gitignore`, `.mcp-file-access` or config.

In the mcp-coder repository itself, `--update` refuses (exit 1) and default `init` skips the deploy: its `.claude/` is the bundled source.

**Toolkit:** before deploying, init reads `[tool.mcp-coder.toolkit]`. With `mcp-tools-py` everything is deployed. With any other toolkit, `knowledge_base/python.md` is skipped and a reminder to adapt the generic files is printed ([Adapting Deployed Files](repository-setup/README.md#adapting-deployed-files-non-python-repos)). A missing or invalid table is logged as a warning with the config error, then handled as for another toolkit; the toolkit never makes init fail.

The `.gitignore` step runs in both modes and is idempotent. It adds the VSCodeClaude entries, then the session-log lines in a `# mcp-coder session logs` block, each time only those missing. If the file cannot be read or written it is logged as a warning, the remaining steps still run, and the command fails. Report line for the session logs: `Gitignore: /.mcp-coder/*, /logs/ added | present` (`added` lists only the lines added).

Also in both modes, init creates or completes the mcp-workspace rules file `.mcp-file-access` and then gitignores `.scratch/`:

- **Rules file:** created with the template rules (`read-only` for `/.vscodeclaude_status.txt`, `/.mcp.json`, `/.mcp.linux.json`, `/.mcp.macos.json`, `/.claude/settings.json`, `/.claude/settings.local.json`; `read-write /.scratch/`). An existing file gets only the template rules whose pattern it lacks, appended at the end, so they win over earlier rules; init warns when an appended rule changes the level an existing rule gives. An invalid file is left unchanged with a warning. If the file cannot be written, the command fails after the remaining steps.
- **`.scratch/`:** added to `.gitignore` only when the rules file is valid and keeps `.scratch/` writable for MCP.
- Report lines: `File access rules: created | N rules added | unchanged | invalid (<problem>)` and `Gitignore: .scratch/ added | present | skipped (<reason>)`.

Commit `.gitignore` and `.mcp-file-access` afterwards.

```bash
mcp-coder init                                   # config + bundled resources
mcp-coder init --just-skills                     # deploy missing resources only
mcp-coder init --just-skills --update --dry-run  # preview a refresh
mcp-coder init --just-skills --update            # refresh deployed resources
mcp-coder init --project-dir /path/to/project
```

## verify

The report has these sections: environment, `CONFIG` (the `config.toml` location, parse errors, missing required fields and unknown keys with a "did you mean" hint; boolean settings show their value, `true` or `false`), `PROMPTS`, project configuration, `FILE ACCESS` (the `.mcp-file-access` rules file of the workspace and of each reference project passed to the mcp-workspace server in `.mcp.json`; an invalid file or a rejected reference exits 1, a reference whose path does not exist is `[WARN] path not found` when it has `url=` and `[ERR] rejected: path not found` without), `GIT` (including commit signing), `GITHUB` (token and security checks), `COORDINATOR` (one row for the checkout, matched by its `origin` remote, and one per reference project of the mcp-workspace server in `.mcp.json`: `[OK] section <name>` or `[WARN] no [coordinator.repos.*] section for <owner/repo>: not watched, merged or dispatched`; matched by `owner/repo`, case-insensitive, host ignored, as `watch` does; omitted when the config has no `[coordinator.repos.*]` sections), `JENKINS` and `JENKINS JOBS` (only when `[jenkins]` is set), the Claude CLI, the active LLM provider and where it came from, LangChain (when it is the provider), the MCP servers, `LLM TEST` (MCP edit smoke test and a test prompt) and MLflow. Exits 1 exactly when the report prints an `[ERR]` row; problems that don't fail verify are `[WARN]` rows. The smoke test is skipped with a warning when `.mcp-file-access` leaves `.scratch/` hidden or read-only for MCP, or is invalid (the problems are listed in FILE ACCESS).

The project section has a `Claude settings` `[ERR]` row (with a "remove key" hint) for each Claude settings file whose `env` block sets a launcher variable, for any provider, and fails verify; an unreadable settings file is a `[WARN]` row. With the Claude provider the `--settings` file is scanned too, and `LLM TEST` is skipped while an override exists. Details: [environments.md](environments/environments.md#claude-settings-must-not-set-launcher-variables).

`[WARN]`, exit unaffected: MLflow not installed or disabled, a missing package in the environment section, a failing model listing under `--check-models`, `issue_conversation` on for the checkout's repository (matched by its `origin` remote) while `.github/workflows/analyse-command.yml` is missing (CONFIG; the file must also be on the default branch), a repo without a `[coordinator.repos.*]` section (COORDINATOR), and failures in the MCP SERVERS section of the inactive provider (shown for completeness). A missing `langchain_core` is `[ERR]` and fails verify. With the Claude provider, an unreadable `claude mcp list` output is a `claude mcp list` row `[ERR] could not be read` in MCP SERVERS (via Claude Code). The sample sections written by `mcp-coder init` count as sections, so the COORDINATOR warnings appear until those sections are edited to real repos.

Upgrading: on a machine whose mcp-workspace predates mcp-workspace#499, reinstall it; older versions print failed warning-severity GIT and GITHUB checks as `[ERR]`, which now makes verify exit 1.

It also reports `[tool.mcp-coder]` keys: unknown keys, retired keys and keys in the wrong file. Most appear in the project section; unknown `prompts` keys and `prompts` defined in both files appear in `PROMPTS`. See [Checked by verify](configuration/project-config.md#checked-by-verify).

- `--llm-method METHOD` checks that provider instead of the configured one.
- `--check-models` lists the models available to the configured LangChain backend (needs network).
- `--list-mcp-tools` lists the MCP tools, grouped by server.

## check branch-status

- `--ci-timeout SECONDS` polls until CI finishes for the current HEAD or the timeout passes (default 0: a single snapshot). A run older than local HEAD doesn't end the wait. On timeout it reports the current status. Human mode shows a start line and a "still waiting" line about every 60 s; `--llm-truncate` makes the output LLM-friendly and silences them. A `Wait:` line in the report shows how long it waited. The branch must be on `origin`; otherwise the wait is skipped with a "Push branch…" recommendation.
- `--fix [N]` tries to fix CI failures with up to N fix attempts (`--fix` alone = 4; default 0 = read-only). After each attempt it waits for the new CI run and stops as soon as CI passes. `--llm-method`, `--mcp-config` and `--settings` apply to the fixes.
- `--wait-for-pr` waits for PR creation (up to `--pr-timeout` seconds, default 600), then runs the normal check. `--pr-timeout 0` exits 1 straight away. Exits 2 when the PR lookup fails, or when there is no local `origin/<branch>` ref and no PR exists (push first); if a PR exists, the check continues.
- `--fail-on-reviews` exits non-zero unless PR reviews are proven clean and renders the Review Gate header (default: informational).

**Failure conditions.** The command exits non-zero when CI failed, `--wait-for-pr` expired without a PR, fix attempts failed, or (with `--fail-on-reviews`) PR reviews block merge or cannot be determined. The waits tolerate up to 3 consecutive API errors, each logged as a warning; after that the exit code comes from the report: 2 when CI or the PR state can't be determined. A repository with no CI configured still exits 0.

**Behaviour notes.**

- A stale run (older than local HEAD) keeps the CI wait going.
- A `--ci-timeout` below 15 s still polls.
- `--wait-for-pr` with an upstream that is not `origin/<same name>` exits 2 when no PR exists.
- `--wait-for-pr` plus `--ci-timeout` collects the report twice.
- The PR wait runs first, then the CI wait.
- Three consecutive PR-lookup errors end the PR wait early; a transient lookup error with no PR found exits 1 before `--pr-timeout` runs out.
- Ctrl+C may wait for the current GitHub call to return.
- The per-poll `WARNING` lines ("CI poll error…" / "PR poll error…") still show under `--llm-truncate`.

> **Note:** the linked-branch check is **not** gated on `--fail-on-reviews`: it applies whenever the branch name yields an issue number, so a default run can fail on a stale linked branch. GitHub's linked-branches list (the Development panel's "Create a branch" link) always wins. Only when it is empty are open PRs that close the issue (`Closes #N`) considered: one whose head is the current branch counts as `LINKED_VIA_PR` and does not block; if closing PRs exist but none matches, the state is `MISMATCH` and blocks; with no closing PR either, it is `NOT_LINKED` and blocks.

> **Known limitation:** neither `--fail-on-reviews` nor the linked-branch check is evaluated when `--fix` resolves CI. The `--fix` success path returns before that gate.

```bash
mcp-coder check branch-status
mcp-coder check branch-status --ci-timeout 300 --llm-truncate
mcp-coder check branch-status --ci-timeout 180 --fix 3

# In a script
if mcp-coder check branch-status --ci-timeout 300; then echo "ready"; else echo "not ready"; fi
```

## check file-size

Binary files are skipped. Files listed in an allowlist are excluded.

- `--max-lines` sets the limit (default 600; CI uses 750).
- `--allowlist-file` names the allowlist (default `.large-files-allowlist`): one path per line relative to the project directory, forward slashes; `#` starts a comment, also inline.
- Exit codes: 0 pass, 1 violations, 2 when the allowlist cannot be read, `--update-allowlist` is given without `--max-lines`, the allowlist path lies outside the project, or the allowlist cannot be written.
- `--update-allowlist` rewrites the allowlist in place. It requires `--max-lines`, and the allowlist must be inside the project. It keeps the leading comment block, writes entries sorted, adds new violations and drops entries for files under the limit, missing files, directories, paths outside the project and non-canonical spellings (`./x`, wrong case). Gitignored or unreadable files are kept. Comments between entries and inline comments are not preserved. It prints the changes, or that the file is up to date, and creates the file only when there is something to allowlist. A path containing `#` cannot be allowlisted; it gets a warning.
- `--show-allowlisted` lists every entry with its line count and marks the removable ones. It always exits 0; pass `--max-lines 750` to match CI.

> **Note:** the "Stale allowlist entries" report and `--show-allowlisted` come from the implementation shared with the `check_file_size` MCP tool. For gitignored or unreadable files, non-canonical spellings and directories they can differ from what `--update-allowlist` keeps.

```bash
mcp-coder check file-size --max-lines 400
mcp-coder check file-size --update-allowlist --max-lines 750
mcp-coder check file-size --show-allowlisted --max-lines 750
```

## gh-tool epic-run-hook

- stdout holds only the decision JSON: the agent's hook parses it, so the command logs nothing to stdout.
- The hook runs the installed `mcp-coder` on `PATH`, also in the mcp_coder checkout: a change to the command applies only after the tool env is updated.
- An installed mcp-coder too old to know the command exits 2 with `invalid choice: 'epic-run-hook'`. Claude Code treats exit 2 as blocking, so the call is refused, never allowed.
- Exit 1 or 127 (incomplete install, command missing) is a non-blocking hook error: Claude Code's normal permission handling applies.
