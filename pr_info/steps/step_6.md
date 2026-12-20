# Step 6 – `verify` warns about a missing `analyse-command.yml`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`: add an
`issue_conversation` probe to `VerifyProbes`, pass `project_dir` to `print_config_section`,
and add an exit-neutral `[WARN]` row when the flag is on but
`.github/workflows/analyse-command.yml` is missing. Write the tests first, then the change,
then the docs. Run the project's checks and make one commit.

## WHERE

- `src/mcp_coder/cli/commands/verify/probes.py` – new field and real probe
- `src/mcp_coder/cli/commands/verify/config.py` – `_print_analyse_action_warning`; `print_config_section` gets `project_dir`
- `src/mcp_coder/cli/commands/verify/command.py` – compute `project_dir` before CONFIG and pass it in
- `tests/cli/commands/verify/conftest.py` – `fake_probes` default
- `tests/cli/commands/verify/test_config.py` – new tests
- `docs/cli-details.md` – the `[WARN]` paragraph (line 46)

## WHAT

```python
# probes.py
from ....utils.repo_config import get_repo_flag
class VerifyProbes:
    ...
    issue_conversation: Callable[[Path], bool]
# real_probes():
    issue_conversation=partial(get_repo_flag, key="issue_conversation"),

# config.py
_ANALYSE_ACTION = Path(".github") / "workflows" / "analyse-command.yml"

def _print_analyse_action_warning(
    project_dir: Path, issue_conversation: Callable[[Path], bool], out: SectionBuilder
) -> None: ...

def print_config_section(
    probes: VerifyProbes, out: SectionBuilder, project_dir: Path
) -> None: ...
```

## ALGORITHM (`_print_analyse_action_warning`)

```
try: on = issue_conversation(project_dir)
except (ValueError, AttributeError): return     # CONFIG already reports bad values / TOML
if not on or (project_dir / _ANALYSE_ACTION).exists(): return
out.add(Row("/analyse Action", STATUS_SYMBOLS["warning"],
    "issue_conversation is on, but .github/workflows/analyse-command.yml is missing — run "
    "mcp-coder gh-tool define-labels --generate-github-actions and commit it to the default branch"))
```

- Call the helper in `print_config_section` right after `_print_retired_env_var_warning`,
  before `out.close()`. It passes `probes.issue_conversation`.
- `command.py`: move
  `project_dir = Path(args.project_dir).resolve() if args.project_dir else Path.cwd()`
  above `print_config_section(probes, out, project_dir)`.
- The row is a `[WARN]`, so the exit code is unchanged (verify exits 1 only for `[ERR]`
  rows). There is no GitHub request: the message says that the file must be on the default branch.
- `get_repo_flag` matches the `origin` remote of `project_dir` exactly against a section's
  `repo_url`. No match → False → no warning; that is accepted. In this repository the
  warning appears when the flag is on, because `analyse-command.yml` is not committed here;
  that is expected.

## Tests (first)

`conftest.py`: add `"issue_conversation": MagicMock(return_value=False)` to the
`fake_probes` defaults. Without it the tests would read the real user config.

`test_config.py`, new class `TestAnalyseActionWarning`. Use `SectionBuilder` with
`out.open("CONFIG")` / `out.close()` and `capsys`, like the existing test:
1. Flag on, file missing → the output contains "analyse-command.yml is missing" and
   "define-labels --generate-github-actions", with the warning marker.
2. Flag on, file present (create it under `tmp_path`) → no such row.
3. Flag off → no such row; the probe is called with `tmp_path`.
4. `@pytest.mark.parametrize("error", [ValueError("bad"), AttributeError("bad")])` – the probe
   raises → no row, no exception.
5. Wiring: `run_verify_err_sections(fake_probes(issue_conversation=probe), tmp_path, capsys)`
   with `probe = MagicMock(return_value=True)`. Expect: `"CONFIG"` is not among the `[ERR]`
   sections, the probe was called with `tmp_path.resolve()`, and the output contains
   "analyse-command.yml is missing". Don't assert the overall exit code: other sections can
   print `[ERR]` rows in `tmp_path`.

## Docs

`docs/cli-details.md:46`, in the `[WARN]`, exit unaffected list, add: "`issue_conversation`
on for the checkout's repository (matched by its `origin` remote) while
`.github/workflows/analyse-command.yml` is missing (CONFIG; the file must also be on the
default branch)".

## DATA

`VerifyProbes` gets one more field. `print_config_section` gets one more parameter, and
its only caller is `command.py`.
