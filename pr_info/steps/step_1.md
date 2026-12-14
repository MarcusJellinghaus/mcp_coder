# Step 1 — ruff selects `PLE` and `PLW`; fix all hits

See [summary.md](./summary.md) (decisions 1–4 and 6 of issue #1860).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement
> step 1 only: enable ruff `PLE` and `PLW` in `pyproject.toml`, disable pylint `W0603`,
> and fix every resulting ruff hit as described below. Make no other changes. Run the
> project's required checks; ruff must be clean over `src`, `tests` and `tools`. One commit.

## Precondition

Before editing, run ruff with `select=["PLE", "PLW"]` on the current tree. If it reports
anything other than `PLW0603` and `PLW2901` hits, write one line to `pr_info/.blocked.txt`
naming the unexpected rule(s) and stop.

## Test-first note

No new tests: this step adds lint rules and renames/refactors without behaviour change.
The "failing test" is ruff itself — after the `pyproject.toml` edit it reports 25 hits;
the step is done when it reports none. Existing tests (e.g.
`tests/hub/ui/test_tree_model_roles.py::test_header_with_attention_keeps_its_tint_and_is_bold`,
`tests/utils/test_ssl_setup.py`, `tests/llm/test_mlflow_logger.py`,
`tests/workflows/vscodeclaude/test_detection*.py`) guard behaviour.

The `hub/ui` tests are `hub_ui_integration` (outside the unit filter) but need only local
PySide6. After the `tree_model.py` and `delegate.py` edits, run them explicitly:
`run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_tree_model_roles.py", "tests/hub/ui/test_delegate.py"])`.

## WHERE / WHAT / HOW

### 1. `pyproject.toml`

`[tool.ruff.lint] select` — replace

```toml
    # PLW1510 only: the PL prefix would re-enable pylint's disabled R category (PLR09xx).
    "PLW1510",
    # PLE2502 bidirectional-unicode: covers bandit B613 (trojansource), which has no S port.
    "PLE2502",
```

with

```toml
    # PLE and PLW: ruff takes over pylint's E/W checks while developing, because
    # pylint runs only in CI (#1860).
    # Not PL as a whole: PL would also enable PLR, pylint's refactor
    # category, which is off here (#1163).
    # PLE includes PLE2502 bidirectional-unicode: covers bandit B613 (trojansource), which has no S port.
    "PLE",
    "PLW",
```

Keep the `PLC0415` entry and `explicit-preview-rules = true` unchanged.

`[tool.pylint.messages_control] disable` — add, next to `"W0611"`:

```toml
    "W0603",   # global-statement — owned by ruff PLW0603
```

### 2. `PLW0603` — `hub/ui/tree_model.py` (decision 1)

Replace the `_BOLD` global + its docstring + the `global` body with a cached function
(the file must not grow; it is near the 750-line limit):

```python
@functools.lru_cache(maxsize=1)
def _bold() -> QFont:
    """Return a font that sets only the weight; created on first use, then cached.

    Its resolve mask holds only the weight, so the view's font (family, zoomed
    size) still applies to the rest when the delegate resolves it.
    """
    font = QFont()
    font.setBold(True)
    return font
```

`functools` is already imported. Callers of `_bold()` are unchanged.

### 3. `PLW0603` — keep the global, one suppression per line (decisions 1, 2)

On each `global` line, replace the whole trailing comment with exactly:
`# noqa: PLW0603  # module-level state, reset by tests`

- `src/mcp_coder/llm/mlflow_logger.py`: `global _mlflow_available` (in `is_mlflow_available`),
  `global _global_logger`
- `src/mcp_coder/utils/toolkit_runner.py`: `global _bash_drop_warned`
- `src/mcp_coder/workflows/vscodeclaude/detection.py`: all five `global` lines
- `src/mcp_coder/utils/ssl_setup.py`: `global _injected` (already has `# noqa: PLW0603`;
  drop `# pylint: disable=global-statement`, add the reason)

After this, no `# pylint: disable=global-statement` remains in the repo.

### 4. `PLW2901` — rename the loop variable (decision 3)

ALGORITHM (same at every site):

```
for <name> in ...:          ->  for raw_<name> in ...:
    <reads before the rebinding use raw_<name>>
    <name> = f(<name>)      ->      <name> = f(raw_<name>)
    ... rest unchanged (keeps using <name>)
```

When the rebinding is conditional (`if cond: <name> = f(<name>)`), bind `<name>`
unconditionally so it is never unbound: `<name> = f(raw_<name>) if cond else raw_<name>`.

Sites (13 hits, 11 lines):

| File | Loop | New loop variable(s) |
|---|---|---|
| `src/mcp_coder/hub/ui/delegate.py` (~320–329) | `for part, font, pen, elide in (...)` | `raw_part` — see the exact edit below |
| `src/mcp_coder/install/_phases.py` (~133) | `for extra in config.extras.split(",")` | `raw_extra` |
| `src/mcp_coder/llm/providers/langchain/_mcp_tools.py` (~205) | `for tool in raw_tools` | `raw_tool` (`_sanitize_tool_schema(raw_tool.inputSchema)`, `tool = raw_tool.model_copy(...)`) |
| `src/mcp_coder/toolkits/command/config.py` (~331) | `for depth, raw_steps in table.items()` | `raw_depth` |
| `tests/llm/providers/claude/test_bash_grants_integration.py` (~53) | `line` | `raw_line` |
| `tools/mlflow/_source_transcripts.py` (~118) | `line` | `raw_line` |
| `tools/mlflow/analyze_bash_commands.py` (~191) | `line` | `raw_line` |
| `tools/mlflow/analyze_permission_events.py` (~46) | `line` | `raw_line` |
| `tools/mlflow/get_mlflow_config.py` (~87) | `line` | `raw_line` |
| `tools/workflow_timing/build_timeline.py` (~69) | `for a, b in sorted(intervals)` | `raw_a, raw_b` |
| `tools/workflow_timing/extract_llm_timing.py` (~167) | `for a, b, label in intervals` | `raw_a, raw_b` (`label` unchanged) |

No per-file ignore for `tools/`.

`delegate.py` (`_link_drawer.draw`): the rebinding there is conditional (`if elide:`), so
`part` must be bound on every iteration. Exact edit:

```python
for raw_part, font, pen, elide in (
    (prefix, opt.font, normal, False),
    (link, underlined, colour, False),
    (suffix, opt.font, normal, True),
):
    width = area.right() - left + 1
    if not raw_part or width <= 0:
        continue
    part = (
        metrics.elidedText(raw_part, Qt.TextElideMode.ElideRight, width)
        if elide
        else raw_part
    )
    painter.setFont(font)
    ... rest unchanged (keeps using part)
```

Its tests (`tests/hub/ui/test_delegate.py`) are `hub_ui_integration`, outside the unit
filter: run them with `markers=["hub_ui_integration"]` (see the test-first note).

### 5. Boy Scout (decision 6)

`tests/integration/test_verify_llm_integration.py`: remove the stale `  # noqa: PLW0127`
from `import mcp_coder.llm.mlflow_logger as _ml`.

## DATA

No new data structures or return values. `_bold()` still returns one shared `QFont`.

## Done when

- ruff (project config) reports no findings over `src`, `tests`, `tools`.
- The PLE/PLW hit set is checked with both ruff versions: the gate's ruff
  (`run_ruff_check`, mcp-tools-py env, `ruff>=0.16.8`) and CI's ruff (`dev` extra,
  `ruff~=0.17.2`; the CI `ruff` job on the step's push, via `check_branch_status`). If
  the two report different hits, record the mismatch (rule, file, both versions) in a
  short note at the end of this file.
- No `# pylint: disable=global-statement` left; every `noqa: PLW0603` carries a reason.
- `tree_model.py` is not longer than before.
- The project's required checks pass.
