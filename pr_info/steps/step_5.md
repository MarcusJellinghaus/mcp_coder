# Step 5 — `step_name` in the implement workflow

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> TDD: write the tests first, then the code. Keep it minimal. Run format, mypy, ruff and the
> targeted unit tests for `tests/workflows/implement/`. One commit.

## WHERE

- `src/mcp_coder/workflows/implement/task_processing.py` (`prompt_llm` call ~line 235)
- `src/mcp_coder/workflows/implement/check_loop.py` (~line 210)
- `src/mcp_coder/workflows/implement/finalisation.py` (~line 92)
- `src/mcp_coder/workflows/implement/task_tracker_prep.py` (`_ask_llm`, `prepare_task_tracker`, `_repair`)
- New: `tests/workflows/implement/test_step_names.py` — task_processing cases only
  (`test_task_processing.py` is at 724/750 lines — edit existing assertions there, don't add tests).
- Tests added to the existing files of their modules: `test_check_loop_fix_turns.py`
  (check_loop), `test_finalisation.py` (finalisation), `test_task_tracker_repair.py`
  (task_tracker_prep).
- Adjust existing exact `prompt_llm` call assertions if any break.

## WHAT

Pass `step_name=` to `prompt_llm` with the same value already given to `store_session`:

| site | step_name |
|---|---|
| task_processing | `f"step_{step_num}"` |
| check_loop | `f"step_{step_num}_check_{turn}"` |
| finalisation | `"finalisation"` |
| task_tracker_prep `_ask_llm` | its new `step_name` keyword |

```python
def _ask_llm(prompt: str, session_id: str | None, *, project_dir: Path, provider: str,
             mcp_config: str | None, settings_file: str | None,
             step_name: str = "task_tracker") -> str | None: ...

def _repair(ask: AskLLM, repair_ask: AskLLM, project_dir: Path,
            original: str, violations: list[str]) -> None: ...
```

## HOW

- `_ask_llm`: pass `step_name=step_name` to both `prompt_llm` and `store_session`
  (replacing the hard-coded `"task_tracker"`).
- `prepare_task_tracker`: build a second binding next to `ask`:
  `repair_ask: AskLLM = partial(_ask_llm, project_dir=..., provider=..., mcp_config=..., settings_file=..., step_name="task_tracker_repair")`
  and call `_repair(ask, repair_ask, project_dir, original.decode("utf-8"), violations)`.
- `_repair`: the restructure path (`_llm_rounds(..., "Task Tracker Restructure Prompt" ...)`)
  uses `repair_ask` — this covers the restructure prompt and its feedback rounds. The
  reset-to-template path keeps `_populate(ask, ...)`. Update the docstring `Args`.

## ALGORITHM

```
prepare_task_tracker: ask = partial(_ask_llm, ...); repair_ask = partial(_ask_llm, ..., step_name="task_tracker_repair")
INVALID -> _repair(ask, repair_ask, ...); EMPTY -> _populate(ask, ...)
_repair: no [x] tasks -> reset + _populate(ask) ; else -> _llm_rounds(repair_ask, ... restructure ...)
```

## DATA

No return-type changes.

## Tests (write first)

Patch `prompt_llm` (and `store_session`) in each module; reuse each target file's setup patterns
(`test_task_processing.py` for the new file).

`tests/workflows/implement/test_step_names.py`:
- task processing step 2 → `prompt_llm` kwargs `step_name == "step_2"`.

`tests/workflows/implement/test_check_loop_fix_turns.py`:
- check-loop fix turn 1 of step 2 → `"step_2_check_1"`.

`tests/workflows/implement/test_finalisation.py`:
- finalisation → `"finalisation"`.

`tests/workflows/implement/test_task_tracker_repair.py`:
- `_ask_llm(..., step_name="task_tracker_repair")` passes the name to `prompt_llm` and
  `store_session`; default is `"task_tracker"`.
- tracker with completed tasks and violations → every `prompt_llm` call made during the
  restructure has `step_name == "task_tracker_repair"`; an EMPTY tracker populate → `"task_tracker"`.
