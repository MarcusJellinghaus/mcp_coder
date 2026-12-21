# Step 3 — Live docs: drop the old watcher

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly.
> Edit by removal wherever possible, and add only the replacement text given here. Leave the
> snapshot docs (`docs/hub/data-inventory/*` except `README.md`, and `docs/hub/watch-contract.md`
> except lines 3 and 39) unchanged. Run the project's checks, then make one commit.

## TDD note

Docs only; no tests. Link checks must still pass: deleting `watch-test-mapping.md`
requires removing its one link (watch-contract line 3).

## WHERE / WHAT

### Delete

- `docs/hub/watch-test-mapping.md`

### `docs/hub/watch-contract.md`

- Line 3: replace "; its tests are mapped in [watch-test-mapping.md](watch-test-mapping.md)."
  with ", removed in #1878."
- Line 39 row → `| \`--list\`, \`--inspect\` | outside the watch | Removed with the old watcher (#1878): \`tools/jenkins_builds.sh --name-pattern\` lists an issue's builds, \`tools/jenkins_download_log.sh\` saves one build's log (mcp-coder repository only) |`

### `docs/hub/architecture.md`

- Line 9 ("Reuse before rewrite"): remove "Jenkins watch" from the list →
  "Coordinator dispatch, vscodeclaude assessment, PR-health and auto-merge already encode the rules; the hub calls them."
- Mermaid node `JT["jenkins_tools: Jenkins watch CLI logic"]` → `JT["jenkins_tools: Jenkins build list and log tools"]`.
- `jenkins_tools` row, Role cell → "Jenkins command lines: build listing, log download, log classifier (`tools/jenkins_*`); uses only `jenkins_operations` and `utils`."
- `jenkins_operations` row: replace
  "the build-name helpers the hub needs (`GROUP_NAME`, `issue_pattern`, `changed_builds`, `list_line`, one build-name parser)"
  with "`changed_builds` and one build-name parser (`parse_build_name`)". Leave the rest of the row as it is.
- Line 62 (argparse contract): replace
  "the hub must not import `jenkins_tools` modules that reach `argparse` (`watch_issues` → `watch_since` → `watch_output`); G5 moves the helpers the hub needs into `jenkins_operations`."
  with "the hub must not import `jenkins_tools` (its command lines use `argparse`); G5 moved the helpers the hub needs into `jenkins_operations`."

### `docs/hub/open-decisions.md` (D-05)

Replace "used by the hub; Jenkins watch uses the same function for its stuck check (F15, adapter `jenkins_tools/watch_stuck.py`)."
with "used by the hub and, through it, by `mcp-coder watch` for its stuck check (F15)."

### `docs/hub/data-model.md`

- Line 260: remove ", moved there from `watch_labels` by G5" from the `status_labels` row.
- Line 62 (`Issue → builds` row): "(verified `GROUP_NAME`)" → "(`parse_build_name`)".
- Line 327 (`repo_name`, `issue`, `step` row): "(`GROUP_NAME`, G5)" → "(`parse_build_name`, G5)".

### `docs/hub/data-inventory/README.md`

After the "Status: snapshot of 2026-12-05 …" paragraph, add one paragraph:
"The old Jenkins watcher the tables name (`jenkins_tools/watch*.py`, `tools/jenkins_watch*`) was removed in #1878; `mcp-coder watch` replaced it."

### `docs/repository-setup/internal.md`

Delete the two table rows `tools/jenkins_watch.py (+ .bat / .sh)` and
`tools/jenkins_watch_follow.py (+ .bat / .sh)`.

### `docs/repository-setup/claude-permissions/design-concept.md` (line 51)

Remove ", `jenkins_watch.sh`, `jenkins_watch_follow.sh` (both fallback until #1878)" from the Bash row.

### `docs/repository-setup/claude-permissions/tool-inventory.md`

- Line 132: "6 entries in `settings.local.json`" → "4 entries in `settings.local.json`";
  in the skill-grant list, "(`mcp-coder watch`, `jenkins_watch`, `config get`)" →
  "(`mcp-coder watch`, `jenkins_builds`, `jenkins_download_log`, `config get`)".
- Line 138 (row `tools/jenkins_builds.sh`, `jenkins_download_log.sh`, `jenkins_download_logs.sh`),
  "Pre-approved by" cell: `settings.local.json` → `settings.local.json`, `jenkins_watch` skill
  (`jenkins_builds.sh`, `jenkins_download_log.sh`).
- Delete the rows `tools/jenkins_watch.sh` and `tools/jenkins_watch_follow.sh`.

## ALGORITHM (final leftover check)

```
search the repo, excluding .scratch/, pr_info/ and docs/hub/data-inventory/*.md other than README.md, for
    (?<!jenkins_)watch_(cli|labels|issues|epic|prs|since|stuck|output)\b|jenkins_watch(_follow)?\.(py|sh|bat)|watch-test-mapping
    (the lookbehind skips run-folder names such as .scratch/jenkins_watch_epic<epic>_… in the skills)
allowed hits: .claude/settings.local.json (user edits after merge),
    docs/hub/watch-contract.md (snapshot: lines 3, 66, 140)
search for "#1879" next to "noqa" → no hits (RUF100 is off, so this is checked by hand)
any other hit → fix it if it is one of the issue's listed places; else write one line to pr_info/.blocked.txt and stop
run the project's checks; the issue requires tach, lint-imports, vulture, mypy, ruff and the unit tests to pass
```

## DATA

None.

## Commit

`docs: remove the old Jenkins watcher from the live docs`
