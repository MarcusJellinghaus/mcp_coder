# Step 4 — Source layout and "What is supported"

Issue point 6. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`). Implement
> step 4 only: add the "Source layout" section to `python.md`, correct its
> `[tool.setuptools.*]` statement, add the "What is supported" table to the setup README,
> link it from the root README, and soften the wording in `toolkits.md`. Run the project's
> checks, then make one commit.

## WHERE

- `docs/repository-setup/python.md` — new section `## Source Layout` (anchor
  `#source-layout`), after the whole `## pyproject.toml` section (after
  `### Prompt Configuration`, before `## .python-version`); the "**Other sections**"
  paragraph
- `docs/repository-setup/README.md` — new section `## What Is Supported` directly after
  "Overview" (anchor `#what-is-supported`)
- `README.md` (root) — "Status and scope"
- `docs/configuration/toolkits.md` — "same workflow behaviour as Python" (around line 207)

## WHAT

1. `python.md`, "Source Layout":
   - The checks look in `src/` and `tests/`, or in the folders named by
     `[tool.setuptools.packages.find] where` and `[tool.pytest.ini_options] testpaths`.
     Recommended: `src/<package>/` plus `tests/`.
   - Code elsewhere → name the folders, move the code, or use mcp-coder with checks off
     (link added in step 6; for now no link).
   - Exception: `where = ["."]` with `tests/` breaks mypy
     (MarcusJellinghaus/mcp-tools-py#353).
   - Behaviour today: neither folder exists → the checks fail with an error. Only one exists
     → code elsewhere is skipped and reported as ok (MarcusJellinghaus/mcp-tools-py#352).
2. `python.md`, "**Other sections**": correct it — `[tool.setuptools.packages.find]` is
   read by the checks (source folders); other packaging sections (`[tool.setuptools_scm]`,
   …) are not used by mcp-coder workflows.
3. Setup `README.md`, "What Is Supported" (verbatim from the issue; rows 1–2 link to
   `python.md#source-layout` instead of repeating its rules):

   | Project | Support |
   |---|---|
   | Python, code in `src/` and `tests/` or in the folders named in `pyproject.toml` | Supported; `src/<package>/` plus `tests/` recommended |
   | Python, code elsewhere (e.g. `server.py` in the root) | Workflow with checks off; full run untested |
   | Other languages | Experimental: `command` toolkit and setup steps in `mcp-coder.toml`; adapt skills and agents by hand. Plan review and part of implement were run on one npm repo |

4. Root `README.md`, "Status and scope": add a link to
   `docs/repository-setup/README.md#what-is-supported` (e.g. one sentence under the table).
5. `toolkits.md`: replace "so any stack (npm, Rust, Java, …) gets the same workflow
   behaviour as Python" with wording that does not overstate support: any stack can run the
   workflow's `format`, `check` and `test` actions through it; support is experimental (link
   `../repository-setup/README.md#what-is-supported`).

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): document the source layout and what is supported`
