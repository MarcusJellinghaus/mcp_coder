# Summary — #1989 docs(repository-setup): gaps found while setting up an existing repo

## Goal

Fix gaps and errors in the repository setup guide (`docs/repository-setup/`) found while
preparing a fork with existing Python code (one `server.py` in the root, no tests), plus one
small code change: `mcp-coder init` writes read-only rules for the platform MCP files.

## Architectural / design changes

- **Platform MCP files are committed, not gitignored.** `.mcp.json` (Windows form) plus
  `.mcp.macos.json` / `.mcp.linux.json` for each system used. VSCodeClaude needs the file for
  its platform (`workspace._MCP_CONFIG_FILES`, no fallback) and raises `FileNotFoundError`
  without it. The old advice to gitignore `.mcp.*.json` is removed.
- **`init` protects them.** `FILE_ACCESS_TEMPLATE_RULES` in
  `src/mcp_coder/cli/commands/init_file_access.py` gains `read-only /.mcp.linux.json` and
  `read-only /.mcp.macos.json`. Existing repos get them on their next `init` (the existing
  "append missing rules" logic already handles this). No other code changes: no new
  function, no new warning. The template stays a subset of this repo's own
  `.mcp-file-access`, which already holds both rules (`TestTemplateDrift`).
- **One home per fact in the docs.** The "who reads which MCP file" table lives only in
  `claude-code.md`; the full template-rule list only in `repo.md` and `docs/cli-details.md`;
  the adoption TOML example only in the setup `README.md`. Other pages link to them.
- **Support scope made explicit.** A "What is supported" table: Python in `src/` + `tests/`
  (or the folders named in `pyproject.toml`) is supported; Python code elsewhere runs with
  checks off; other languages are experimental.
- **"Checks off" is defined** (empty `implement_task`, `implement_final`, `rebase`,
  `rebase_automated` bindings; `format_code = false`; a line in the repo's
  `.claude/CLAUDE.md`). Adopting an existing project = step 1 checks off, step 2 checks on.

## Constraints (all steps)

- Leave the two issue-workflow YAML blocks in `github.md` unchanged
  (`tests/cli/commands/test_define_labels_actions.py` reads them).
- Keep the headings behind `README.md#adapting-deployed-files-non-python-repos`,
  `README.md#files-shared-with-other-projects` and `claude-code.md#launcher-scripts`.
- Out of scope: choosing the MCP config by system (#1990), `verify` warnings for disabled
  issues, mcp-tools-py#352/#353, Jenkins on Linux/macOS (AutoRunner#4).

## Files modified

| File | Steps |
|---|---|
| `src/mcp_coder/cli/commands/init_file_access.py` | 1 |
| `tests/cli/commands/test_init_file_access.py` | 1 |
| `docs/cli-details.md` | 1 |
| `docs/repository-setup/repo.md` | 1, 2, 12 |
| `docs/repository-setup/claude-code.md` | 1, 2, 8, 9, 11 |
| `docs/repository-setup/README.md` | 1, 2, 3, 4, 6, 7, 8, 9 |
| `README.md` (root) | 2, 3, 4 |
| `docs/coordinator-vscodeclaude.md` | 2 |
| `docs/cli-reference.md` | 2 |
| `docs/configuration/config.md` | 2 |
| `docs/repository-setup/python.md` | 4, 5, 7 |
| `docs/configuration/toolkits.md` | 4 |
| `docs/repository-setup/github.md` | 10 |

No files or folders are created besides these plan files.

## Steps

1. Template rules for the platform MCP files (code + test + rule docs) — issue point 1 (code)
2. Commit the platform MCP files (docs) — points 1 (docs), 2
3. Checklist order: toolkit before `init` — point 3
4. Source layout and "What is supported" — point 6
5. Dev packages for the project `.venv` — point 9
6. Adopting an existing project, with forks — points 4, 7
7. `mcp-coder.toml` for Python repos — point 5
8. Minimal file list — point 8
9. Launchers — point 10
10. CI example pinned by SHA — point 11
11. `jenkins_watch` note — point 12
12. Rebase interpreter — point 13
