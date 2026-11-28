# Step 8: `tools/reinstall_local.*` wrap `mcp-coder setup --refresh`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_8.md`) only. Scripts cannot be tested automatically here;
change only the install call and the header comments. Run pylint, mypy and the
fast pytest selection (to confirm nothing else broke), format, and commit once.
Do not add a `[tool.mcp-coder.setup]` table to `pyproject.toml`.

## WHERE

- `tools/reinstall_local.bat`, `tools/reinstall_local.sh`
- `docs/environments/environments.md` ("How `reinstall_local.bat` Does It"),
  `docs/repository-setup/README.md` (tools table),
  `docs/repository-setup/internal.md`, `docs/getting-started/installation.md`

## WHAT / HOW

Keep the driver discovery (an `mcp-coder` outside `<repo>/.venv`) and the venv
activation unchanged. Replace the `install` call:

`reinstall_local.bat`:

```bat
"%MC%" setup --project-dir "%REPO%" --refresh
if errorlevel 1 (
    echo [FAIL] mcp-coder setup failed
    exit /b 1
)
```

`reinstall_local.sh`:

```sh
if ! "$MC" setup --project-dir "$REPO_DIR" --refresh; then
    echo "[FAIL] mcp-coder setup failed"
    [ "$_SOURCED" = "1" ] && return 1 || exit 1
fi
```

- Drop `--extra-packages` (mlflow and langchain-anthropic come with the `dev`
  extra; nothing imports `langchain`).
- Header comments: "drives `mcp-coder setup --refresh`"; the reason for an
  outside driver now reads "setup rewrites the repo venv's mcp-coder".

## ALGORITHM

```
find mcp-coder outside <repo>/.venv (unchanged)
mcp-coder setup --project-dir <repo> --refresh   -> fail -> [FAIL], exit 1
activate <repo>/.venv in the caller's shell (unchanged)
```

## DATA

None. Effect: the mcp-coder checkout gets a setup record; the `python`
built-in's `uv sync` sequence replaces `install` without `--use-sync`
(intended).

## Docs

- `docs/environments/environments.md` "How `reinstall_local.bat` Does It":
  thin wrapper over `mcp-coder setup --project-dir <repo> --refresh`, writes
  the setup record so `claude.bat` / `claude.sh` see a current setup; driver
  rule unchanged; no `--extra-packages`.
- `docs/repository-setup/README.md` tools table and
  `docs/repository-setup/internal.md`: "Editable dev reinstall via
  `mcp-coder setup --refresh`".
- `docs/getting-started/installation.md`: adjust the `reinstall_local` text to
  say it runs `mcp-coder setup`.
