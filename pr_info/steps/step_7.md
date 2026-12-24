# Step 7 — `mcp-coder.toml` for Python repos

Issue point 5. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`). Implement
> step 7 only: say in the setup README and in `python.md` that `mcp-coder.toml` works for
> Python repos too, linking the example from step 6. Run the project's checks, then make one
> commit.

## WHERE

- `docs/repository-setup/README.md` — "Non-Python Repos", **Config** bullet (keep the
  heading "Adapting Deployed Files (Non-Python Repos)" unchanged)
- `docs/repository-setup/python.md` — new section `## Using mcp-coder.toml`, after the
  whole `## pyproject.toml` section (so `### Prompt Configuration` stays under it). Section
  order in `python.md` after this step: `## pyproject.toml` (with Key Sections and Prompt
  Configuration) → `## Source Layout` (step 4) → `## Dev Packages` (step 5) →
  `## Using mcp-coder.toml` (this step) → `## .python-version`. Insert it directly after
  "Dev Packages".

## WHAT

1. Setup `README.md`, **Config** bullet: one sentence — a root `mcp-coder.toml` works for
   Python repos too; example:
   [Adopting an Existing Project](#adopting-an-existing-project).
2. `python.md`, "Using mcp-coder.toml":
   - `pyproject.toml` can stay untouched while checks are off and the setup steps are
     declared in `mcp-coder.toml`. Example: link
     `README.md#adopting-an-existing-project` (no second copy of the TOML).
   - A standard layout alone is not enough:
     - checks need a declared formatter, unless `format_code = false`
     - the default `python` setup step needs a `dev` extra
   - Read only from `pyproject.toml`: formatter choice, `packages.find`,
     `script-directories`, `[tool.mcp-coder.install]`.

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): mcp-coder.toml works for Python repos`
