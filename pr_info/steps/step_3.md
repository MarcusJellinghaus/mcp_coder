# Step 3: Setup record, written by `run_setup`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_3.md`) only. Write the tests first, then the code. Run
pylint, mypy, lint-imports, tach and the fast pytest selection, format, and
commit once.

## WHERE

- New `src/mcp_coder/install/setup_state.py` (record part only; the check
  comes in step 4)
- `src/mcp_coder/install/project_setup.py`
- New `tests/install/test_setup_state.py`; `tests/install/test_project_setup.py`
- `docs/configuration/setup.md`, `docs/architecture/architecture.md`

## WHAT

```python
RECORD_PATH = ".mcp-coder/setup.json"   # also the gitignore probe path
_NOT_IGNORED = "No paths are ignored."  # git_check_ignore's "none" output
_PYTHON_INPUTS = ("pyproject.toml", "uv.lock")
_ABSENT = "absent"

def step_hash(step: SetupStep, skip_overrides: bool) -> str: ...
def step_inputs(step: SetupStep) -> tuple[str, ...]: ...
def input_hash(path: Path) -> str: ...
def _snapshot(config: SetupConfig, project_dir: Path, skip_overrides: bool) -> list[dict[str, Any]]: ...
def read_record(project_dir: Path) -> list[dict[str, Any]] | None: ...
def write_record(project_dir: Path, config: SetupConfig, skip_overrides: bool) -> None: ...
def _record_ignored(project_dir: Path) -> bool: ...
```

## HOW

- Imports: `hashlib`, `json`, `logging`; `is_git_repository`,
  `git_check_ignore` from `..mcp_workspace_git`; `SetupConfig`, `SetupStep`
  from `..utils.setup_config`.
- `project_setup.run_setup`:
  - after the "no steps" early return and **before** `before = _dirty_paths(...)`:
    `(project_dir / RECORD_PATH).unlink(missing_ok=True)`;
  - after the changed-files check passed (end of function):
    `write_record(project_dir, config, skip_overrides)`.
- Do not reuse `_mcp_coder_dir_problem` (in `workflows`, a higher layer).

## ALGORITHM

```
step_hash: data = {"argv": list|None, "builtin": str|None, "inputs": list(step.inputs), "check": list|None}
           if step.builtin == "python": data["skip_overrides"] = skip_overrides
           return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
step_inputs: _PYTHON_INPUTS if step.builtin == "python" else step.inputs
input_hash: regular file -> sha256(read_bytes()).hexdigest(); not a file or OSError -> "absent"
_snapshot: [{"hash": step_hash(s, so), "inputs": {p: input_hash(project_dir / p) for p in step_inputs(s)}} for s in steps]
write_record: if not _record_ignored -> logger.warning("... not gitignored; no setup record written"); return
              mkdir parent; write json.dumps({"steps": snapshot}, indent=2); OSError -> logger.warning
_record_ignored: not is_git_repository -> True; try git_check_ignore(project_dir, pathspec=[RECORD_PATH])
                 except Exception -> logger.warning(...), False; return output.strip() != _NOT_IGNORED
read_record: json.loads; return data["steps"] if it is a list of dicts with str "hash" and dict "inputs";
             OSError / ValueError / KeyError / TypeError / wrong shape -> None
```

`_record_ignored` catches broad `Exception` (like `_mcp_coder_dir_problem`),
with `# pylint: disable=broad-exception-caught` and a comment why.

## DATA

Record file:

```json
{"steps": [{"hash": "<sha256>", "inputs": {"pyproject.toml": "<sha256>", "uv.lock": "absent"}}]}
```

Input hashes are taken after the steps ran (inside `write_record`).

## Tests (write first)

`tests/install/test_setup_state.py` (use `tmp_path`, patch
`is_git_repository` / `git_check_ignore` in `mcp_coder.install.setup_state`):

- `step_hash`: stable for equal steps; differs for changed `argv`, `inputs`,
  `check`; ignores `name` and `timeout`; `skip_overrides` changes only the
  `python` step's hash.
- `step_inputs`: python → `("pyproject.toml", "uv.lock")`; argv → its `inputs`.
- `input_hash`: file → sha256 of bytes; missing file and directory → `"absent"`.
- `write_record` + `read_record` round trip; non-git dir writes the record;
  ignored path writes; "No paths are ignored." → no file + warning logged;
  `git_check_ignore` raising → no file + warning.
- `read_record`: missing, corrupt JSON, wrong shape → `None`.

`tests/install/test_project_setup.py`: add `write_record` (patched as
`f"{_MOD}.write_record"`) to the `mocks` fixture so existing tests do not
touch git; new tests:

- an existing `.mcp-coder/setup.json` is deleted before `_dirty_paths` runs
  (assert inside the `status` mock side effect that the file is gone);
- `write_record` called once with `(project_dir, config, skip_overrides)` after
  success;
- not called when a step fails or when setup changed files.

## Docs

- `docs/configuration/setup.md`: new short section "Setup record":
  `.mcp-coder/setup.json`, written only after every step and the changed-files
  check passed, deleted at the start of setup; not written (with a warning)
  when the path is not gitignored or the probe fails; written in a non-git
  directory. Content: step-definition hashes (`name`, `timeout`, `--refresh`
  left out; `--skip-overrides` only in the `python` step) and input hashes.
- `docs/architecture/architecture.md` (`install` row): mention
  `install/setup_state.py` — the setup record and `setup --check`.
