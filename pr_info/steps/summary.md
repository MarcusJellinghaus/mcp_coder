# Summary — #1654 Pytest rule: targeted tests while working, full unit suite once per step

## Goal

Implement steps run the full unit suite ~1.4 times per step (~87 % of pytest
time). New rule: while working, run only the changed modules' tests; run the
full unit suite once, before finishing; on failure re-run only the failed
tests and the changed modules' tests. Misses are caught later (implement steps:
`implement_final` gate; elsewhere: CI).

The timing tools must be able to count this reliably, so the tools CSV gets
two columns that classify each pytest call from its *full* arguments (the
`args` column is cut at 200 characters, which hides test paths after a long
`-m` filter).

## Architectural / design changes

- **Rule location:** `.claude/CLAUDE.md` "Code quality checks" defines the
  rule and the unit filter. The mcp-tools-py toolkit fragment (already merged
  upstream) defers to it ("as the project's rules define it").
  `src/mcp_coder/prompts/prompts.md`, the bindings (`DEFAULT_BINDINGS`) and
  `.claude/knowledge_base/python.md` stay unchanged.
- **One unit filter everywhere it is copied:** excludes all 13 registered
  markers ending in `integration` — the same set as the `implement_final`
  gate's `test@quick`. The old copies missed `mlflow_integration` and
  `integration`. CI's unit job (`ci.yml`) keeps its own set.
- **Recipes pass the filter via `markers=`**, never `-m` in `extra_args`
  (mcp-tools-py drops `-m` when both are given). Arguments already in
  `addopts` (`-n auto`, `--tb=short`) are no longer passed.
- **Timing data model:** `llm_timing_tools.csv` gains `test_paths`
  (`True`/`False`) and `pytest_kind` (`targeted` / `unit_suite` / `other`) for
  pytest rows; `""` for every other row. Computed by one helper,
  `_pytest_columns`, in `extract_llm_timing.py`. `args` is unchanged.
- **Timing report:** `analyze_llm_timing.py` prints a per-step pytest split
  (calls, total, median and calls per turn, per `pytest_kind`) whenever
  `pytest` is in `--args-for` (the default). `llm_time_report.py` passes
  `--args-for pytest` in its "By workflow step" section, so the split appears
  without the Jenkins join.

## Steps

| Step | Content | Commit |
|---|---|---|
| 1 | Rule and filter copies (CLAUDE.md, architecture doc, `.run` XML, `.bat`) — docs/config only | `docs: pytest rule — targeted tests while working, full unit suite once` |
| 2 | Timing tools: extractor columns, analyzer split, report section, tests, README | `feat(tools): classify pytest calls as targeted / unit suite in timing tools` |

The extractor columns and the analyzer split are one feature (the analyzer
reads the column contract the extractor writes), so they share step 2.

## Files

Modified:

- `.claude/CLAUDE.md` — "Code quality checks": **Pytest:** rule, recipes, `Markers:` line, debug hint
- `docs/architecture/architecture.md` — "Quality gates" bullet
- `.run/pytest in tests - just unit tests.run.xml` — `-m` expression
- `tools/get_pytest_performance_stats.bat` — `-m` expression of the unit run
- `tools/workflow_timing/extract_llm_timing.py` — `_VALUE_OPTIONS`, `_pytest_columns`, docstring
- `tools/workflow_timing/analyze_llm_timing.py` — `print_pytest_split`, call in `main`, docstring
- `tools/workflow_timing/llm_time_report.py` — `--args-for pytest` in "By workflow step"
- `tools/workflow_timing/README.md` — tools CSV column list, split mention
- `tests/tools/workflow_timing/test_llm_timing.py` — `_pytest_columns` tests, extra assertions in `test_analyse_turn_rebuilds_timeline`

Created:

- `tests/tools/workflow_timing/test_analyze_llm_timing.py` — split output of `analyze_llm_timing.main`
- `tests/tools/workflow_timing/test_llm_time_report.py` — the report shows the split without Jenkins

## Unit filter (exact string, used in every copy)

```
not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration
```
