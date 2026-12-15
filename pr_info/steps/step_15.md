# Step 15 — Architecture docs and the "after" measurement

## Goal
Document the rule from the acceptance criteria and record the after numbers next to the baseline from step 1.

## WHERE
- `docs/architecture/architecture.md`: the `cli` row of the package table, plus a short "CLI commands" paragraph
- `src/mcp_coder/cli/__init__.py`: module docstring (Responsibility) mentions the registry
- `pr_info/startup_measurements.md`: "After" table
- Probe (not committed): `.scratch/test_probe_1766_startup.py`, recreated from `pr_info/steps/step_1.md`

## WHAT
Text to add (adapt the wording to the file's style, keep it short):
- `cli` row: "Argument parsing and command routing. `cli/registry.py` lists every command; a command is one
  registry entry plus one module with `configure_<name>(parser)` and its handler."
- Paragraph "CLI commands":
  - command modules are imported only by dispatch (`registry.load`), never at the top of `main.py`,
    `pipeline.py` or another command module;
  - a new command = one `CommandEntry` in `cli/registry.py` (in parser order, and in a `HELP_CATEGORIES` list
    if visible) + one module under `cli/commands/`;
  - `cli/pipeline.py` owns logging setup, traffic-log context, crash logging and the error boundaries; workflow
    commands receive a `CommandContext` (`cli/context.py`);
  - `tests/cli/test_startup_imports.py` guards that `--version`, `--help` and a light command load no other
    command module and no `mcp_coder.workflows` module.

## Measurement
Recreate the probe exactly as in step 1, run it, fill in the "After" table in `pr_info/startup_measurements.md`
(same columns), and add one line under the tables: the full startup gain needs #1545 (`import mcp_coder`).
Delete the probe file afterwards. `pr_info/` is removed by the create-pr workflow, so copy the two tables into
the PR description when the PR is written.

## Tests
`tests/docs/` checks must keep passing (links, cli reference). No code change in this step.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_15.md`. Implement step 15 only: update
> `docs/architecture/architecture.md` and the `cli/__init__.py` docstring with the registry rule, recreate the
> step-1 probe, fill in the "After" table of `pr_info/startup_measurements.md`, and delete the probe.
> If the "After" numbers show any `mcp_coder.workflows.*` module for `--version` or `--help`, write one line to
> `pr_info/.blocked.txt` with the numbers and stop.
