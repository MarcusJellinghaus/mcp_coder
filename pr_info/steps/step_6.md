# Step 6 — Adopting an existing project, with forks

Issue points 4 and 7. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`). Implement
> step 6 only: add the "Adopting an Existing Project" section with its "Forks" subsection to
> the setup README, and link it from `python.md` "Source Layout". Run the project's checks,
> then make one commit.

## WHERE

- `docs/repository-setup/README.md` — new `## Adopting an Existing Project` (anchor
  `#adopting-an-existing-project`) directly after "Quick Setup Checklist", with
  `### Forks`
- `docs/repository-setup/python.md` — "Source Layout": turn "use mcp-coder with checks off"
  into a link to `README.md#adopting-an-existing-project`

## WHAT

Content (from the issue):

- Step 1: add only the mcp-coder files, checks off. Step 2: turn the checks on.
- Checks off means all of:
  - empty `implement_task`, `implement_final`, `rebase` and `rebase_automated` bindings
  - `format_code = false`
  - a line in the repo's `.claude/CLAUDE.md` that checks are off
- A toolkit is still required. `toolkit = "command"` alone does not turn checks off.
- A Python repo configures the `mcp-tools-py` toolkit from the start. Step 2 is then only:
  remove the empty bindings, and remove the "checks are off" line from the repo's
  `.claude/CLAUDE.md`. `format_code = false` can go once a formatter is declared.
- Example (this is the only copy; other pages link here):

  ```toml
  # mcp-coder.toml
  [tool.mcp-coder]
  format_code = false

  [tool.mcp-coder.toolkit]
  toolkit = "mcp-tools-py"

  [tool.mcp-coder.toolkit.bindings]
  implement_task = []
  implement_final = []
  rebase = []
  rebase_automated = []

  # Only if the default install doesn't fit:
  [tool.mcp-coder.setup]
  steps = [
    { name = "venv", argv = ["uv", "venv", "--allow-existing", "--python", "3.11", ".venv"] },
    { name = "deps", argv = ["uv", "pip", "install", "--python", ".venv", "-r", "requirements.txt"], inputs = ["requirements.txt"] },
  ]
  ```

- Why start with checks off:
  - Existing findings cost up to 3 fix turns per task, pull unrelated fixes into the diff
    and stop the run at the final checks.
  - The formatter rewrites the source, test and script folders, and fails if no formatter
    is declared.
- If the default `python` setup step doesn't fit, declare `[tool.mcp-coder.setup]` steps
  (link `../configuration/setup.md`).

`### Forks`:

- Issues are off by default. Enable them in the repo settings; the documented fine-grained
  token can't.
- GitHub may keep Actions disabled until you enable them. Both issue workflows need them.
- Keep upstream files unchanged where possible.
- Start upstream PR branches from `upstream/main`.

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): add adopting an existing project and forks`
