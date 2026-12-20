# Step 3 – Config template shows the optional repo flags

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`: add the four
optional repo flags as commented lines to the config template and to its copy in the docs,
and add `issue_conversation = true` to the docs example. Write the tests first. Run the
project's checks and make one commit.

## WHERE

- `src/mcp_coder/utils/user_config_template.py` – template string in `create_default_config`
- `tests/utils/test_user_config_template.py` – new tests
- `docs/configuration/config.md` – "Configuration Template" block (~lines 105–113) and the
  `[coordinator.repos.*]` "Example" block (~lines 731–741)

## WHAT

`create_default_config() -> bool` – no change to the signature or the logic. Insert these
lines after `post_issue_comments = true` in `[coordinator.repos.mcp_coder]`, before the
blank line and the `[coordinator.repos.mcp_workspace]` header. If they came after that
header, uncommenting them would apply them to the wrong repository.

```toml
# Optional, default: false; read where the workflows run (the Jenkins executor):
# auto_review_plan = true  # a bot reviews the plan (status-14)
# auto_review_implementation = true  # a bot reviews the implementation (status-17)
# auto_merge = true  # squash-merge the PR once CI passes on its HEAD
# Optional, default: false; read where the coordinator or hub and define-labels run.
# If those are different machines, set it in both config files:
# issue_conversation = true  # /analyse and /analyse_auto GitHub commands
```

The lines use `= true`, because uncommenting `= false` would change nothing. They stay
commented out, so a new config behaves as before.

## Tests (first) – in `test_user_config_template.py`

Write the template to `tmp_path` (monkeypatch `get_config_file_path`, as the existing tests do).

1. `test_optional_repo_flags_commented_in_first_repo_section`: for each of
   `auto_review_plan`, `auto_review_implementation`, `auto_merge` and `issue_conversation`, the line
   `# <key> = true` exists. Its index is greater than the index of `[coordinator.repos.mcp_coder]`
   and smaller than the index of `[coordinator.repos.mcp_workspace]`.
2. `test_optional_repo_flags_inactive`: `tomllib.loads(text)["coordinator"]["repos"]["mcp_coder"]`
   has none of the four keys.

## Docs

- `config.md` "Configuration Template": insert the same lines at the same place. Don't fix
  the other differences between the two copies.
- `config.md` `[coordinator.repos.*]` example: add `issue_conversation = true` after
  `auto_merge = true`. The settings table already describes the flag.

## DATA

The template stays valid TOML, and the parsed values are unchanged.
