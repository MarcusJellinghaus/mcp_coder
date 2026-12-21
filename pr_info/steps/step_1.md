# Step 1 — `toolkits.md`: external-markers in the mcp-tools-py section

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`:
> edit only `docs/configuration/toolkits.md`, section `## mcp-tools-py`, to the
> target text below. Docs only — one commit.

## WHERE

`docs/configuration/toolkits.md`, section `## mcp-tools-py`.

## WHAT

Four text edits; no functions, no code.

## Precondition

The section still contains the sentence "`[tool.mcp-coder.toolkit.mcp-tools-py]`
section is accepted but `PythonToolkit` ignores it". If it does not, write one
line to `pr_info/.blocked.txt` and stop.

## HOW — target text

### a. Settings bullet (places 1 + 2)

Replace the bullet starting "Its own settings stay in `[tool.mcp-tools-py]`"
with:

```markdown
- Settings in `[tool.mcp-tools-py]`: `formatter`, `<tool>-timeout`
  (e.g. `pytest-timeout`), `check-timeout`, `script-directories`.
  `script-directories` lists folders of scripts that get the formatter, ruff,
  pylint and mypy, but not vulture, bandit, deptry, coverage or pytest; it needs
  mcp-tools-py with #308 (earlier versions ignore it). The toolkit section
  `[tool.mcp-coder.toolkit.mcp-tools-py]` takes
  [`external-markers`](https://github.com/MarcusJellinghaus/mcp-tools-py/blob/main/docs/pyproject-configuration.md#toolmcp-codertoolkitmcp-tools-py-external-markers--testunattended-exclusions),
  which replaces the markers `test@unattended` excludes — unset = the default
  list, `[]` = exclude nothing, entries are bare marker names; it needs
  mcp-tools-py with #344 (earlier versions ignore it).
```

### b. Authoritative-files line

```markdown
As of mcp-tools-py's `toolkit.py`, `toolkit_checks.py`, `toolkit_pytest.py` and
`utils/project_config.py`, which are authoritative:
```

### c. `test` / `quick` row (`test@quick` note)

```markdown
| `test` | `quick` | pytest without the registered markers ending in `integration` (`error` if the marker list can't be read; unfiltered if none is registered); not affected by `external-markers`: a listed marker not ending in `integration` still runs here | 300 s |
```

### d. `unattended` row (places 3 + 4)

```markdown
| | `unattended` | one pytest run per marker group, each without the excluded markers (default: `claude_cli_integration`, `copilot_cli_integration`, `langchain_integration`, `llm_integration`, `jenkins_integration`, `install_integration`; overridden by `external-markers`); `strict_markers=false`; an invalid `external-markers` → `error`, no tests run | 1800 s per run |
```

Leave every other row and line of the section unchanged.

## ALGORITHM

```
read section ## mcp-tools-py
replace settings bullet with (a)
replace authoritative line with (b)
replace quick row with (c), unattended row with (d)
read the section back: link copied exactly, table renders (one line per row)
```

## DATA

None. Tests: not applicable (docs only; no test reads this content).

## Commit

`docs(toolkits): document mcp-tools-py external-markers`
