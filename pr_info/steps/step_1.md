# Step 1 — docs: external-markers in `toolkits.md` and `toolkit-interface.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`:
> edit only `docs/configuration/toolkits.md` (section `## mcp-tools-py`) and
> `docs/architecture/toolkit-interface.md` (the `check_instructions.unattended`
> bullet) to the target text below. Docs only — one commit.

## WHERE

- `docs/configuration/toolkits.md`, section `## mcp-tools-py`.
- `docs/architecture/toolkit-interface.md`, section `### Prompt slots and fragments`.

## WHAT

Four text edits in `toolkits.md`, one bullet rewritten in
`toolkit-interface.md`; no functions, no code.

## Preconditions

- `toolkits.md`'s `## mcp-tools-py` section still contains the substring
  "`PythonToolkit` ignores it".
- `toolkit-interface.md`'s `check_instructions.unattended` bullet still
  contains the substring "provider dropped the Bash grants".

If either does not hold, write one line to `pr_info/.blocked.txt` and stop.

## HOW — target text

### a. `toolkits.md` — settings bullet (places 1 + 2)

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

### b. `toolkits.md` — authoritative-files line

```markdown
As of mcp-tools-py's `toolkit.py`, `toolkit_checks.py`, `toolkit_pytest.py` and
`utils/project_config.py`, which are authoritative:
```

### c. `toolkits.md` — `test` / `quick` row (`test@quick` note)

```markdown
| `test` | `quick` | pytest without the registered markers ending in `integration` (`error` if the marker list can't be read; unfiltered if none is registered); not affected by `external-markers`: a listed marker not ending in `integration` still runs here | 300 s |
```

### d. `toolkits.md` — `unattended` row (places 3 + 4)

```markdown
| | `unattended` | one pytest run per marker group, each without the excluded markers (default: `claude_cli_integration`, `copilot_cli_integration`, `langchain_integration`, `llm_integration`, `jenkins_integration`, `install_integration`; overridden by `external-markers`); `strict_markers=false`; an invalid `external-markers` → `error`, no tests run | 1800 s per run |
```

Leave every other row and line of the section unchanged.

### e. `toolkit-interface.md` — `check_instructions.unattended` bullet (place 5)

Replace the `check_instructions.unattended` bullet with:

```markdown
- `check_instructions.unattended` fills the regression-fix prompt's test-filter
  line when the active rebase binding (`rebase` for `mcp-coder rebase`,
  `rebase_automated` for the review and fix_conflict rebase fallback) requests
  `test@unattended` — both do by default. It is empty otherwise, when the
  provider dropped the Bash grants, and when the toolkit's fragment is empty
  (e.g. an invalid `external-markers` in mcp-tools-py; `external-markers = []`
  still gives a non-empty fragment).
```

General wording only — don't list command-toolkit cases; "the toolkit's
fragment is empty" already covers them.

## ALGORITHM

```
read toolkits.md section ## mcp-tools-py
replace settings bullet with (a), authoritative line with (b)
replace quick row with (c), unattended row with (d)
replace the check_instructions.unattended bullet in toolkit-interface.md with (e)
read both back: link copied exactly, table renders (one line per row)
```

## DATA

None. Tests: not applicable (docs only; no test reads this content).

## Commit

`docs(toolkits): document mcp-tools-py external-markers`
