# Step 4 – `init` always names the GitHub setup command

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`: `init` prints the
`define-labels --generate-github-actions` step both for a new and for an existing config.
Write the tests first, then the change. Run the project's checks and make one commit.

## WHERE

- `src/mcp_coder/cli/commands/init.py` – new module constant `_GITHUB_SETUP_STEP`, used in
  step 5 of `execute_init` (config creation)
- `tests/cli/commands/test_init.py` – extend `test_init_creates_config_success` and
  `test_init_config_already_exists`, and `test_just_skills_skips_config`

## WHAT

```python
# Printed after the config step; init doesn't run the command itself: init only works on
# local files, and define-labels changes the repository on GitHub.
_GITHUB_SETUP_STEP = (
    "  mcp-coder gh-tool define-labels --generate-github-actions",
    "      Syncs the workflow labels on GitHub and writes the GitHub Actions for /approve",
    "      and /analyse; commit the generated files in .github/workflows/.",
    "      For /analyse, first set issue_conversation = true for the repository in config.toml.",
)
```

## ALGORITHM (config block of `execute_init`, inside `if not args.just_skills:`)

```
if created:
    log "Created default config at: …", "Please update it …", "Next steps:",
        "  mcp-coder verify          Check your setup"          # old define-labels line removed
else:
    log "Config already exists: …", "Next step:"
for line in _GITHUB_SETUP_STEP: logger.log(OUTPUT, line)
```

- `--just-skills` skips the whole block, so no step is printed.
- A dry run returns before this block (it requires `--update`), so no step is printed.
- `init --update` without `--just-skills` reaches the block and prints the step; that is accepted.

## Tests (first) – in `test_init.py`

1. `test_init_creates_config_success`: also assert
   `"define-labels --generate-github-actions" in caplog.text`, `".github/workflows/"` and
   `"issue_conversation = true"`.
2. `test_init_config_already_exists`: assert `"define-labels --generate-github-actions"` is
   in caplog and `"Next steps:"` is not.
3. Extend the existing `test_just_skills_skips_config` (it already asserts that
   `create_default_config` is not called): add the `caplog` fixture, run `execute_init` inside
   `caplog.at_level(logging.DEBUG)`, and assert `"define-labels" not in caplog.text`.

## DATA

Return codes are unchanged.
