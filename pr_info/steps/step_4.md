# Step 4 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Docs only; no code changes. Describe the behaviour of the summary's two tables, in the wording
already used by each file; keep each edit short. Commit once when the project's checks pass.

## WHERE / WHAT

- `docs/cli-reference.md` (`install` options, ~line 120). The file is at 749 of the 750-line
  limit: both edits must replace existing text with no net new lines — one sentence each plus a
  link to `docs/configuration/setup.md#built-in-python` for the detail. Before committing, run
  `check_file_size` and confirm the file is still at or under 750 lines.
  - `--extras`: default `[tool.mcp-coder.install] extras`, else `dev`; with
    `--source local --use-sync`, `dev` is still requested when the project defines it
    (statically or as a dynamic `optional-dependencies` extra), is a uv workspace root, or is
    packaged without a `[project]` table (that case keeps failing); plain `uv sync` only when
    the project is known not to define `dev`.
  - `--use-sync`: the editable install is skipped when the project is not a package.
- `docs/configuration/project-config.md` (`install` row, ~line 23): default `extras` = `dev`;
  on `--source local --use-sync`, plain `uv sync` only when the project is known not to define
  `dev` (same rule as the `--extras` entry above).
- `docs/configuration/setup.md`, section "Built-in `python`": add the fallback (`dev` → plain
  `uv sync` when no `dev` extra; a `dev` dependency group is then installed if uv's default
  groups include it; packaged projects without `[project]` still need declared extras) and the
  editable install (skipped for `[tool.uv] package = false`, workspace roots and non-packages;
  tolerated failure, logged, for `[project]` without `[build-system]`).
- `docs/repository-setup/README.md` (contract table, ~line 236): `extras` row — default `dev`
  when defined, else plain `uv sync`; the failure case is a packaged project without `[project]`.
- `docs/repository-setup/python.md` (~line 67): replace "needs a `dev` extra" with the new rule.
- `docs/getting-started/installation.md` ("Optional extras", ~line 118): fallback `dev`, except on
  `--source local --use-sync` (setup), where it depends on the project as above.

## HOW / ALGORITHM / DATA

None — prose only. Link to `docs/configuration/setup.md#built-in-python` instead of repeating the
full rule where a file only needs a pointer.

## TESTS

- None (docs only).
- Slow / integration tests: none.
