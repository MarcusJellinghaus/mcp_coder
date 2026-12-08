# Step 5 — Hub actions `open_repo_session` / `verify_repo` and the folder resolver

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only. Write the tests first, then the code. Run pylint, mypy, lint-imports and the fast pytest set, run the formatter, and make exactly one commit. Do not edit `hub/core/engine.py`.

## WHERE

- New `src/mcp_coder/hub/core/actions/repo_extras.py`
- `src/mcp_coder/hub/core/actions/__init__.py` — append `VERIFY_REPO`, `OPEN_REPO_SESSION` to `ACTIONS`
- New `tests/hub/core/actions/test_repo_extras.py`

## WHAT

```python
@dataclass(frozen=True)
class RepoFolder:
    path: Path
    local: bool  # True = the user's local_path clone (open-only)

LOCAL_PATH_VERIFY_REASON = (
    "Verify is off for local_path: mcp-coder verify starts Claude and "
    "writes a smoke-test file under .scratch/"
)

def resolve_repo_folder(repo: RepoName, local_path: Path | None) -> RepoFolder | str:
    """The repo's folder, or why it has none (never raises for a missing base)."""

def open_repo_session_disabled(repo: RepoName) -> str | None: ...
def verify_repo_disabled(repo: RepoName) -> str | None: ...

OPEN_REPO_SESSION = Action(id="open_repo_session", label="Open session", order=200,
                           scope="repo", applies=_repo_given, run=_open_run, long_running=True)
VERIFY_REPO = Action(id="verify_repo", label="Verify", order=210,
                     scope="repo", applies=_repo_given, run=_verify_run, long_running=True)
```

Reuse `VERIFY_COMMAND`, `VERIFY_TIMEOUT_SECONDS` from `.menu`; `execute_command` from `mcp_coder.utils.subprocess_runner`; `get_repo_folder_path`, `prepare_and_launch_repo_session`, `open_local_clone` from `workflows.vscodeclaude.repo_session`; `load_vscodeclaude_config`, `load_repo_vscodeclaude_config` from `workflows.vscodeclaude.config`; `get_config_values` from `mcp_coder.utils.user_config` (only for `local_path` in the `_disabled` callbacks).

## ALGORITHM

```
resolve_repo_folder(repo, local_path):
  if local_path is not None: return RepoFolder(local_path, local=True)
  try: base = load_vscodeclaude_config()["workspace_base"]
  except ValueError as exc: return str(exc)   # not configured / path does not exist
  return RepoFolder(get_repo_folder_path(base, repo), local=False)

*_disabled(repo): try: read local_path via get_config_values(section "coordinator.repos.<repo>")
                  folder = resolve_repo_folder(...); str -> reason; verify + local -> LOCAL_PATH_VERIFY_REASON; else None
                  except Exception as exc: return str(exc)

_open_run(ctx, row):
  if ctx.options.no_launch: ok=False "--no-launch: no session opened"
  ref = ctx.registry.by_name(ctx.repo) (None -> ok=False "unknown repo"); folder = resolve_repo_folder(ref.name, ref.local_path)
  str -> ok=False folder; local -> open_local_clone(folder.path); else prepare_and_launch_repo_session(folder.path, ref.repo_url, load_repo_vscodeclaude_config(ref.name))
  return ok=True f"opened {folder.path}"

_verify_run(ctx, row):
  ref/folder as above; str -> ok=False; local -> ok=False LOCAL_PATH_VERIFY_REASON
  if not folder.path.is_dir(): ok=False "Open session first"
  res = execute_command([*VERIFY_COMMAND, "--project-dir", str(path)], cwd=str(path), timeout_seconds=VERIFY_TIMEOUT_SECONDS)
  timed_out / execution_error -> ok=False (same texts as run_verify)
  return ActionResult(ok=res.return_code == 0, message=f"verify {repo}: exit {code}", payload=res.stdout + res.stderr)
```

`ctx.registry` / config are read at run time (the dialog's snapshot is frozen). No `SESSIONS_LOCK` / `DETECTION_LOCK`. Exceptions from the launch propagate; the engine turns them into `ok=False`.

## DATA

`ActionResult(ok, message, payload)`; `payload` is the verify output `str` (open: `None`).

## Tests (write first)

Build `ActionContext` like `tests/hub/core/actions/test_menu.py::_ctx` with `repo=RepoName("a")`; registry from `make_repo_ref` (use `dataclasses.replace(ref, local_path=...)`). Patch on `repo_extras`: `get_config_values` (for `local_path`), `load_vscodeclaude_config`, `execute_command`, `prepare_and_launch_repo_session`, `open_local_clone`, `load_repo_vscodeclaude_config`.

- Both actions are in `ACTIONS`, `scope == "repo"`, `long_running is True`.
- One action per repo at a time (pattern of `tests/hub/core/test_engine_busy.py`, real engine, no wall-clock bounds): create the standard folder `tmp_path / "a_repo"` and patch `repo_extras.load_vscodeclaude_config` to return `workspace_base=str(tmp_path)`, so `_verify_run` gets past the "Open session first" check; patch `repo_extras.execute_command` to block on a `threading.Event`; start `verify_repo` for repo `a`; once it is running, `run_action("open_repo_session", repo=a)` resolves `ok=False`, message `"repo is busy"`; an action on repo `b` (e.g. `open_repo_session` with `prepare_and_launch_repo_session` patched) is accepted and resolves `ok=True`; set the event in a `finally`, then the verify future resolves.
- `resolve_repo_folder`: local_path wins (`load_vscodeclaude_config` not called); standard folder `<base>/a_repo`; `load_vscodeclaude_config` raising `ValueError("workspace_base not configured ...")` → that message is the reason, no exception.
- `_disabled` callbacks: `load_vscodeclaude_config` raising → its message as reason for both; local_path → open enabled, verify `LOCAL_PATH_VERIFY_REASON`; `get_config_values` raising → reason string, no exception.
- open: `--no-launch` → `ok=False`, nothing launched; local → `open_local_clone` only; standard → `prepare_and_launch_repo_session(folder, url, cfg)`.
- verify: argv `[*VERIFY_COMMAND, "--project-dir", folder]`, `cwd=folder`, timeout 300; exit 0 → `ok=True`; exit 1 → `ok=False`, payload has the output; missing folder → `ok=False`, message "Open session first", `execute_command` not called; local → `ok=False`; timeout → `ok=False`.
