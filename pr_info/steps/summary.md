# Summary — #1882 init: refresh shared .claude files (`--update` with `--dry-run`)

## Goal

`mcp-coder init [--just-skills] --update [--dry-run]` refreshes a repo's shared
`.claude/{skills,knowledge_base,agents}` files from mcp_coder's bundled copy, prints one line
per file, and never deletes files. Default `init` (no `--update`) keeps today's behaviour and
output: it never overwrites.

## Architectural / design changes

All logic stays in `src/mcp_coder/cli/commands/init.py`; no new module.

1. **One source-file filter for both modes.** `_source_files(source_dir, skip_python)` returns
   the relative paths to deploy. It drops mcp-coder-only files (`MCP_CODER_ONLY`) and, with
   `skip_python`, `knowledge_base/python.md`. Default deploy (`_deploy_skills`) and update
   (`_update_skills`) both iterate it.
2. **mcp-coder-only files are never deployed.** `MCP_CODER_ONLY` is a tuple of posix prefixes
   next to `DEPLOY_SUBDIRS`: `"agents/epic-run-operator.md"`, `"skills/epic_run/"`. Matched
   with `rel.as_posix().startswith(prefix)`, so exact files and folder prefixes work alike.
   Applies to every deploy.
3. **One repo marker helper.** `_is_mcp_coder_repo(path)` checks for
   `src/mcp_coder/__init__.py`. `_find_claude_source_dir` uses it per ancestor;
   `execute_init` uses it on the project dir as the self-overwrite guard. It replaces today's
   `source_dir.resolve() == target_base.resolve()` comparison: default mode skips the deploy
   there (existing "Skipping deploy" message), `--update` refuses with exit 1.
4. **Update in one pass.** `_update_skills(source_dir, project_dir, skip_python, dry_run)`
   decides each file's outcome — `added` / `overwritten` / `unchanged` / `not in source` —
   writes unless `dry_run`, logs one line per file plus a summary line naming the source path
   and `mcp_coder.__version__`, and returns `dict[str, str]` (posix rel path → outcome).
   - `unchanged` compares UTF-8 text after `normalize_line_endings` (CRLF vs LF is unchanged).
   - Added files: `shutil.copy2`; overwritten files: `write_repo_text` (keeps the target's
     dominant line ending, else LF).
   - `not in source`: files in the target's three folders that are not in the source list —
     includes target copies of mcp-coder-only files; `python.md` is ignored when
     `skip_python`. Never deleted.
5. **Dry run is an early return.** `execute_init` returns 0 right after the deploy step when
   `--dry-run`, so `.gitignore`, session-log, `.mcp-file-access` and config steps never run.
6. **New flags read with `getattr(args, ..., False)`** in `execute_init`, so hand-built
   `argparse.Namespace` objects in existing tests need no change.
7. **`--dry-run` requires `--update`:** two-line check in `main()` right after `parse_args`,
   via `parser.error(...)` (argparse error, exit 2).
8. **`normalize_line_endings`** is re-exported by the `mcp_coder.utils.fs` shim and imported
   from there (import-linter `mcp_coder_utils_isolation`).
9. **`_GENERIC_REMINDER`** points at `--update` instead of "delete them".

## Files created or modified

| File | Change |
|---|---|
| `src/mcp_coder/cli/commands/init.py` | `MCP_CODER_ONLY`, `_is_mcp_coder_repo`, `_source_files`, `_update_skills`; `_deploy_skills` and `_find_claude_source_dir` use the helpers; `execute_init` guard / update / dry run; reminder text |
| `src/mcp_coder/utils/fs.py` | re-export `normalize_line_endings` |
| `src/mcp_coder/cli/parsers.py` | `--update`, `--dry-run`; `--just-skills` help text |
| `src/mcp_coder/cli/main.py` | `--dry-run` without `--update` → `parser.error` |
| `tests/cli/commands/test_init_deploy_skills.py` | filter, marker, exclusion and `_update_skills` tests |
| `tests/cli/commands/test_init.py` | self-guard, update/dry-run `execute_init` tests, parser flag tests |
| `tests/cli/test_main.py` | `--dry-run` without `--update` rejected |
| `tests/utils/test_fs_shim.py` | expected `__all__` |
| `.claude/CLAUDE.md` | `utils.fs` row of the shim table |
| `docs/cli-details.md`, `docs/cli-reference.md` | `--update`, `--dry-run`, report format |
| `docs/repository-setup/README.md` | "never overwrites" passages; `skills/epic_run/` row; epic-run-operator not deployed |
| `docs/repository-setup/claude-code.md` | refresh with `--update` |
| `docs/repository-setup/agent-permissions.md` | stale "never overwrites … delete" and "`init` also deploys `epic-run-operator`" passages |

## Steps

1. Shared source filter, mcp-coder-only exclusions, repo marker, default-mode self-guard.
2. `normalize_line_endings` shim + `_update_skills`.
3. CLI wiring: flags, `--dry-run` check, `execute_init` update / dry run / refusal, reminder.
4. Docs.

## Out of scope

CLAUDE.md and `.claude/settings*.json` deployment; running the refresh in sibling repos; the
after-merge chore sections in the sibling chore lists.
