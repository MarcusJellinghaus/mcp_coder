# Summary – #1954: show optional repo settings and a half-done `/analyse` setup

## Goal

New users should learn from their config file, from `init`, from `define-labels` and from
`verify` that optional features such as `/analyse` exist and how to set them up. If
`/analyse` is only half set up, one of these tools should say so.

## Behaviour changes

| Where | Before | After |
|-------|--------|-------|
| Reply of `/analyse` and `/analyse_auto` (generated `analyse-command.yml`) | `✅ Status set to … (from …): the bot starts the analysis.` | `✅ Status set to … (from …).` Refusal replies unchanged |
| `define-labels --generate-github-actions` / `--all`, flag off, no `analyse-command.yml` | silent | one OUTPUT line: `/analyse` is not set up, because `issue_conversation` is not on for this repository in this machine's config (also in a dry run) |
| Config template (`create_default_config`) | no optional repo flags | commented `auto_review_plan`, `auto_review_implementation`, `auto_merge`, `issue_conversation` (`= true`, "default: false") in the first repo section |
| `init` (not `--just-skills`, not a dry run) | "Next steps" only for a new config; names `define-labels` without `--generate-github-actions` | always names `mcp-coder gh-tool define-labels --generate-github-actions`, says to commit `.github/workflows/`, and to set `issue_conversation = true` first for `/analyse` |
| `verify` CONFIG, valid boolean | `<key> configured (config.toml)` | `<key> true (config.toml)` / `<key> false (config.toml)` |
| `verify` CONFIG, `issue_conversation` on for this checkout, `.github/workflows/analyse-command.yml` missing | nothing | `[WARN]` row naming the command that creates it and that the file must be on the default branch |

## Architectural / design changes

There are no new modules or classes, and no new dependencies between layers.

- **`VerifyProbes`** (`cli/commands/verify/probes.py`) gets one field,
  `issue_conversation: Callable[[Path], bool]`. The real probe is
  `partial(get_repo_flag, key="issue_conversation")`. This keeps the git and remote lookup
  out of `utils/user_config.py`, and tests inject a fake instead of reading the real user config.
- **`print_config_section`** (`cli/commands/verify/config.py`) gets a `project_dir: Path`
  parameter. `_run_verify` computes `project_dir` before it prints CONFIG. A new helper
  `_print_analyse_action_warning` adds the exit-neutral `[WARN]` row, like the existing
  `_print_retired_env_var_warning`. It catches `ValueError` / `AttributeError` from the
  flag lookup, because CONFIG already reports those problems.
- **`_verify_section`** (`utils/user_config.py`) shows a valid `bool` value. Other types
  still say "configured" because their values can be tokens. A missing boolean stays "not
  configured", because the schema doesn't know the defaults.
- **`init`** gets a module constant `_GITHUB_SETUP_STEP` (a tuple of lines, like
  `_GENERIC_REMINDER`). It is logged after the config step, whether the config was created
  or already existed.
- **`write_github_actions`** gets an `else:` branch for "flag off and no file". The existing
  note for an existing file stays as it is.
- `init` does not run `define-labels`: `init` only works on local files, and `define-labels`
  changes the repository on GitHub.

## Files

Modified (source):
- `src/mcp_coder/cli/commands/define_labels_actions.py` – reply text; the line printed when `/analyse` is not set up
- `src/mcp_coder/utils/user_config_template.py` – commented optional repo flags
- `src/mcp_coder/cli/commands/init.py` – `_GITHUB_SETUP_STEP`, logged for a new and an existing config
- `src/mcp_coder/utils/user_config.py` – `_verify_section` shows boolean values
- `src/mcp_coder/cli/commands/verify/probes.py` – `issue_conversation` probe
- `src/mcp_coder/cli/commands/verify/config.py` – `project_dir` parameter, `_print_analyse_action_warning`
- `src/mcp_coder/cli/commands/verify/command.py` – passes `project_dir` to `print_config_section`

Modified (tests):
- `tests/cli/commands/test_define_labels_actions.py` – pinned reply fragment
- `tests/cli/commands/test_define_labels_analyse_auto.py` – reply test, test for the not-set-up line
- `tests/utils/test_user_config_template.py` – optional flags present, commented, in the first repo section
- `tests/cli/commands/test_init.py` – setup step for a new and an existing config, none with `--just-skills`
- `tests/utils/test_verify_config.py` – boolean values shown
- `tests/cli/commands/verify/conftest.py` – `issue_conversation` in `fake_probes` (returns False)
- `tests/cli/commands/verify/test_config.py` – the warning row

Modified (docs):
- `docs/getting-started/label-setup.md`, `docs/cli-reference.md` (`define-labels`, edited in place: the file is close to the size limit)
- `docs/configuration/config.md` – template copy and `[coordinator.repos.*]` example
- `docs/cli-details.md` – `verify`: boolean values and the new warning

Created: none (besides these plan files).

## Out of scope

- A `verify` check for the opposite case (action file present but flag off).
- Other differences between the two copies of the config template.
- Any GitHub request from `verify`: it only looks at the local checkout.

## Steps

1. `/analyse` reply only confirms the status
2. `define-labels` says when `/analyse` is not set up
3. Config template shows the optional repo flags
4. `init` always names the GitHub setup command
5. `verify` shows boolean values
6. `verify` warns about a missing `analyse-command.yml`
