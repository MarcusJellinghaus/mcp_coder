# Summary — #1350: move mcp_workspace import rules to import-linter, forbid `gh` argv

## Goal

`tools/check_forbidden_calls.py` enforces two import boundaries with a regex scan
(`workspace-git-direct-import`, `workspace-github-direct-import`). Import boundaries
belong in `.importlinter`, where every other library isolation lives. At the same time
the script's argv rules cover `git` and the quality tools, but not `gh`.

## Architectural / design changes

- **Import boundary moves to import-linter.** New forbidden contract
  `mcp_workspace_isolation`: `source_modules = mcp_coder`, `forbidden_modules =
  mcp_workspace`, with the four legitimate importers in `ignore_imports`
  (`mcp_coder.mcp_workspace`, `mcp_coder.mcp_workspace_git`,
  `mcp_coder.mcp_workspace_github`, `mcp_coder.checks.branch_status`). Same pattern as
  `mcp_coder_utils_isolation`, `jenkins_library_isolation`, `truststore_isolation`,
  `textual_library_isolation`.
- **Accepted trade-off:** import-linter folds external subpackages into the top-level
  `mcp_workspace`, so the contract cannot stop an allowed importer from using another
  part of mcp-workspace (e.g. the git shim importing `github_operations`). The shims are
  small; review covers it. No tach change (`depends_on` only governs `mcp_coder` modules).
- **Ignore list is the allowlist.** A new `mcp_workspace` importer must be added to
  `ignore_imports` deliberately; removing or renaming one of the four importers must
  update `ignore_imports` in the same change (an unmatched ignore fails import-linter).
- **`check_forbidden_calls.py` becomes argv-only.** It keeps `git` and `quality-tools`
  and gains a `gh` rule (`\[\s*"gh"`, scan `src/`, no excludes, message
  "use `mcp_coder.mcp_workspace_github`"). No allowlist: zero hits today, as for `git`.
- **Docs follow #1181's style:** no rule-by-rule list; only the prose describing the
  script and the shim boundary changes.

## Files modified

| File | Change |
|---|---|
| `.importlinter` | Replace the two "MCP Workspace Git/GitHub Operations Isolation" comment blocks with the `mcp_workspace_isolation` contract (step 1) |
| `tools/check_forbidden_calls.py` | Remove the two import rules + docstring bullets, and the now-unused `Rule.exclude` field (step 1); add `gh` rule + docstring bullet, drop `gh` from "out of scope" (step 2) |
| `tests/tools/test_check_forbidden_calls.py` | Delete the four `*_import_*` tests (step 1); parametrize the two `git` argv tests over `git`/`gh`, add a clean case (step 2) |
| `docs/architecture/enforcement.md` | "Shim boundary" paragraph: contract guards the package, script guards argv (step 1); name `gh` (step 2) |
| `docs/repository-setup/quality-and-security-checks.md` | `forbidden-calls` bullet: drop import rules (step 1); add `gh` (step 2) |

No files or folders are created (besides these `pr_info/steps/` files). No changes to
`src/`, `tach.toml`, or the `subprocess_isolation` / `quality_tools_isolation`
cross-references to the script.

## Steps

1. [step_1.md](step_1.md) — `mcp_workspace_isolation` contract replaces the script's import rules.
2. [step_2.md](step_2.md) — `gh` argv rule in `check_forbidden_calls.py`.
