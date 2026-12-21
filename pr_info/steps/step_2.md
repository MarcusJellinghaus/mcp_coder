# Step 2 — Automated rebase binding: `test@quick` in this repo

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
Implement this step only: add the bindings table to `pyproject.toml`. Run the
project's checks, then commit once.

## WHERE

- `pyproject.toml` (repo root), after the `[tool.mcp-coder.toolkit]` table
  (currently the end of the file).

## WHAT

```toml
[tool.mcp-coder.toolkit]
toolkit = "mcp-tools-py"

# Automated rebase: unit tests only; CI runs the integration groups after the push.
[tool.mcp-coder.toolkit.bindings]
rebase_automated = ["check@standard", "test@quick"]
```

If a `[tool.mcp-coder.toolkit.bindings]` table already exists in
`pyproject.toml`, add the `rebase_automated` key to it instead of a second
table.

## HOW

No code changes. `load_toolkit_config` (`src/mcp_coder/utils/toolkit_runner.py`)
merges this table over `DEFAULT_BINDINGS`; `get_binding(project_dir,
"rebase_automated")` then returns `("check@standard", "test@quick")` for this
repo. All other entries keep their defaults.

## ALGORITHM

None.

## DATA

`get_binding(<repo root>, "rebase_automated") == ("check@standard", "test@quick")`.

## Tests

No new tests: existing binding tests use temporary projects. The full unit
suite must pass (it loads this `pyproject.toml` wherever a test uses the repo
root). Slow or integration tests: none.

## Commit

`feat(rebase): automated rebase runs test@quick in this repo`
