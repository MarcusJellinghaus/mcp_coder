# Step 1: A running setup process makes a session active

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, then implement step 1 of
> issue #2046 (section "3. Detect sessions through their setup process"). Write the tests
> first, then the code.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/`: `detection.py`, `types.py`,
  `assessment_layers.py`, `assessment.py`
- Tests: `tests/workflows/vscodeclaude/test_detection.py`, `test_assessment_layers.py`,
  `test_types.py`, `conftest.py`

## WHAT

```python
# detection.py
SETUP_MODULE = "mcp_coder.workflows.vscodeclaude.session_setup"
def _scan_setup_folders() -> frozenset[str]: ...   # resolved folder arguments
# DetectionSnapshot:  setup_folders: frozenset[str] = frozenset()
# types.py
LivenessRule.SETUP = "setup_process"
# DetectionSignals:  setup_match: bool = False
```

## HOW

- `capture_detection_snapshot` calls `_scan_setup_folders`.
- `gather_signals` compares `os.path.realpath(folder)` with the set.
- `assess_liveness`: directly after `title_match`, before the `title_authoritative` branch.
- Add `setup_match` to `_flatten` and `_log_assessment`.
- Update the module docstring where it lists what the snapshot holds.

## ALGORITHM

```
if platform.system() == "Windows": return frozenset()    # also with broken pywin32
for proc in psutil.process_iter():                       # no name filter
    argv = proc.cmdline()        # keep as list; skip NoSuchProcess/AccessDenied/Zombie/OSError
    if SETUP_MODULE in argv and an element follows it:
        add os.path.realpath(that element)
```

## DATA

`frozenset[str]` of resolved paths. Whole-path equality only.

## TESTS

- Scan: match; `repo_26` does not match `repo_262`; folder with spaces; folder behind a
  symlink; unreadable process skipped; Windows does not call `process_iter`.
- Liveness: `SETUP` wins over an authoritative title miss; `title_match` wins over `SETUP`.
- `capture_detection_snapshot` tests patch `_scan_setup_folders`.
- `conftest.make_signals` gets `setup_match`.
- Integration tests: none.
