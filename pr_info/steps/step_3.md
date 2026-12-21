# Step 3 — Run folder and CLI flags

## LLM prompt

> Read `pr_info/steps/summary.md` (design point 3) and this file (`pr_info/steps/step_3.md`); the
> contract's "Run folder" section and the epic option rows are in `docs/hub/watch-contract.md`.
> Write the tests first, then create `src/mcp_coder/hub/core/watch/run_state.py` with `run_dir`
> only and change `src/mcp_coder/cli/commands/watch.py`. Keep every `hub` import in the CLI
> function-local. One commit.

## WHERE

- New: `src/mcp_coder/hub/core/watch/run_state.py` (module docstring: "Run-folder I/O of epic
  mode; format and rules: `docs/hub/watch-contract.md`, section Run folder").
- Modified: `src/mcp_coder/cli/commands/watch.py` (`validate_watch`, `_options`, `_watch`).
- Modified: `src/mcp_coder/hub/core/watch/options.py` — docstrings only: `log_dir` "epic mode: the
  run folder"; `entries` "epic: none".
- Tests: new `tests/hub/core/watch/test_run_state.py`; `tests/cli/commands/test_watch.py`.

## WHAT

```python
# run_state.py
SCRATCH = Path(".scratch")

def run_dir(epic: IssueKey, checkout: str | None) -> Path:
    """Return the run folder of an epic: ``.scratch/epic_run_<N>`` for the checkout's repo,
    else ``.scratch/epic_run_<owner>_<repo>_<N>``.

    ``checkout`` is the ``owner/repo`` of the current folder's git remote (``None``: none);
    compared case-insensitively.
    """
```

CLI:

```python
def validate_watch(args, parser) -> None:   # add, when args.epic is not None:
    # --issues / --watch-only / --since, or --log-dir with a value other than the default
    # (WATCH_DEFAULTS["log_dir"]) → parser.error("argument --<flag>: not allowed with argument --epic")
    # (contract: "--log-dir with --epic → exit 2 when its value is not the default")

def _options(args, registry, entries, epic, log_dir: Path) -> WatchOptions:  # log_dir passed in
```

## HOW

- `_watch`: after `_resolve` and the config / Jenkins checks, in epic mode:
  `from ...hub.core.watch.run_state import run_dir` (function-local);
  `identifier = get_repository_identifier(Path.cwd())`;
  `folder = run_dir(epic_key, identifier.full_name if identifier else None)`;
  `folder.mkdir(parents=True, exist_ok=True)` **before** `tee_output(args.output)` (the skill's
  `--output` lies inside the folder). Other modes: `log_dir = args.log_dir` as today.
- The epic's key comes from `RepoIdentifier.from_repo_url(section.repo_url).full_name` as in
  `_options.key`; compute it once and pass it to both.
- `--issues` with `--epic` is now an argument error, so `_resolve` returns no entries in epic mode.
- `EpicWatch` still accepts `options.entries` until step 7 (tests only).
- `--log-dir` keeps its default `.scratch` (`WATCH_DEFAULTS`, also used by `--follow`); only a
  different value is rejected with `--epic`.

## ALGORITHM

```
run_dir(epic, checkout):
    repo, number = epic
    if checkout is not None and checkout.lower() == repo.lower():
        return SCRATCH / f"epic_run_{number}"
    owner, name = repo.split("/", 1)
    return SCRATCH / f"epic_run_{owner}_{name}_{number}"
```

## Tests (write first)

`tests/hub/core/watch/test_run_state.py`:
- same repo → `.scratch/epic_run_40`; case differs → same folder;
- other repo → `.scratch/epic_run_owner_repo_12`; `checkout=None` → other-repo form.

`tests/cli/commands/test_watch.py` (follow the file's existing patching style):
- `--epic 40 --issues 12`, `--epic 40 --watch-only`, `--epic 40 --since 30`,
  `--epic 40 --log-dir x` → exit 2 with "not allowed with argument --epic";
- `--epic 40 --log-dir .scratch` (the default value) accepted, and `run_watch` still receives
  `options.log_dir == run folder`;
- `--issues 12 --watch-only` and `--issues 12 --log-dir x` still accepted;
- epic mode creates the run folder (cwd = `tmp_path`, monkeypatched) before `--output` is opened,
  with `--output <run folder>/watch_1.out` succeeding, and `run_watch` receives
  `options.log_dir == run folder`;
- an existing run folder is reused (no error, nothing deleted).

## DATA

`run_dir` returns a relative `Path` (relative to the current folder, like `--log-dir`'s default).
