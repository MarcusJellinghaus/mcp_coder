# Summary — #1959 docs: external-markers key for mcp-tools-py

## Goal

mcp-tools-py #344 (merged via PR #348) added `external-markers`, read by
`PythonToolkit` from the toolkit section `[tool.mcp-coder.toolkit.mcp-tools-py]`.
It replaces the list of markers `test@unattended` excludes. mcp_coder's docs
still say that section is ignored and that the six excluded markers are fixed.
This change brings two docs in line with mcp-tools-py as merged.

## Architectural / design changes

None. Docs only: no Python code, config, tests or behaviour change in
mcp_coder. mcp_coder sets no `external-markers` itself, so the six built-in
names stay its default.

What the docs now describe (behaviour lives in mcp-tools-py's
`toolkit.py` / `toolkit_pytest.py`):

- `[tool.mcp-coder.toolkit.mcp-tools-py]` is no longer ignored: it takes
  `external-markers` (unset = default list, `[]` = exclude nothing, set =
  replaces the list; bare marker names). Not under `params`.
- `test@unattended` runs one pytest per marker group; 1800 s applies per run;
  an invalid `external-markers` → `error`, no tests run.
- `test@quick` ignores `external-markers`.
- `check_instructions.unattended` is also `""` when the toolkit's fragment is
  empty.

## Files modified

| File | Step | Change |
|------|------|--------|
| `docs/configuration/toolkits.md` | 1 | `## mcp-tools-py`: settings bullet, authoritative-files line, `test` `quick` / `unattended` rows |
| `docs/architecture/toolkit-interface.md` | 2 | `### Prompt slots and fragments`: `check_instructions.unattended` bullet |

No files created (besides these plan files). No folders or modules added.

## Steps

1. [step_1.md](./step_1.md) — `toolkits.md`, mcp-tools-py section (places 1–4, `test@quick` note, authoritative files)
2. [step_2.md](./step_2.md) — `toolkit-interface.md`, `check_instructions.unattended` (place 5)

## Constraints (from the issue)

- Say "toolkit section", not "pyproject.toml"; never suggest `params`.
- The key replaces the built-in list, never extends it.
- Don't quote error or verify wording.
- Link, copied exactly:
  `https://github.com/MarcusJellinghaus/mcp-tools-py/blob/main/docs/pyproject-configuration.md#toolmcp-codertoolkitmcp-tools-py-external-markers--testunattended-exclusions`
