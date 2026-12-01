# Step 3 — `ci_coverage_summary.py`: `ROOT_PACKAGE` and the `src.` prefix fix

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly.
> TDD: update `tests/tools/test_ci_coverage_summary.py` first (the `src.mcp_coder.*` cases
> fail today), then fix `tools/ci_coverage_summary.py`. Run the checks, produce one commit.

## WHERE
- Modify: `tests/tools/test_ci_coverage_summary.py`
- Modify: `tools/ci_coverage_summary.py`
- Reference: mcp-workspace `tools/ci_coverage_summary.py` and
  `tests/tools/test_ci_coverage_summary.py` (`reference_name="mcp-workspace"`).

## WHAT

### Tests first
1. `test_top_level_package_name` parametrize list becomes:
   ```python
   ("src.mcp_coder.llm.providers", "llm"),
   ("src.mcp_coder.cli", "cli"),
   ("src.mcp_coder", "mcp_coder"),
   ("llm.providers", "llm"),
   (".", "mcp_coder"),
   ("cli", "cli"),
   ```
2. `test_parse_coverage_xml_aggregates_by_top_level`: change the package names to the form
   `coverage xml` writes after `coverage combine` — `src.mcp_coder.llm.providers`,
   `src.mcp_coder.llm.utils`, `src.mcp_coder` — and the `filename` attributes to
   `src/mcp_coder/...`. Expected rollups stay `{"llm", "mcp_coder"}` with the same counts.
   Do not add a new test; the relative forms stay covered by the parametrize list.

### Implementation — `tools/ci_coverage_summary.py`
```python
ROOT_PACKAGE = "mcp_coder"

def top_level_package_name(full_name: str) -> str:
    """Bucket a Cobertura package name under its top-level segment.

    ``coverage xml`` run after ``coverage combine`` has no measured root to
    work from, so it names packages from the working directory:
    ``src.mcp_coder.llm.providers`` -> ``llm``. The root package itself
    (loose top-level modules) buckets into the readable ``mcp_coder`` row.
    Names relative to the measured root (``cli.commands``, and ``.`` for the
    root package), which ``coverage xml`` writes when a source is configured,
    bucket the same way.
    """
    relative = full_name.removeprefix(f"src.{ROOT_PACKAGE}").strip(".")
    return relative.split(".")[0] if relative else ROOT_PACKAGE
```
Place `ROOT_PACKAGE` above `MARKER_TRAP_CAVEAT`. Leave `MARKER_TRAP_CAVEAT` and all other
functions unchanged.

## ALGORITHM
```
relative = full_name minus leading "src.mcp_coder", then strip "."
if relative is empty: return ROOT_PACKAGE
return first dotted segment of relative
```

## DATA
`str` bucket name; `parse_coverage_xml` output shape unchanged.

## Verification
Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`fix(tools): bucket src.-prefixed coverage packages per package`
