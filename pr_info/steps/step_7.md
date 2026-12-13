# Step 7 — `/approve` Action refuses `ignore_status` issues

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`: the generated
`approve-command.yml` embeds the `ignore_status` label names from `labels.json` and
refuses such an issue before the promotion lookup; regenerate the committed workflow and
update both doc snippets. Tests first, then code. One commit.

## WHERE
- `src/mcp_coder/cli/commands/define_labels_actions.py`
- `.github/workflows/approve-command.yml` (regenerated)
- `docs/repository-setup/github.md`, `docs/getting-started/label-setup.md` (generator output blocks)
- `tests/cli/commands/test_define_labels_actions.py`

## WHAT
```python
def generate_approve_command_yml(
    promotions: list[tuple[str, str, str | None]],
    ignore_status_labels: Sequence[str] = (),
) -> str: ...
```

## HOW
- New placeholder `__IGNORE_STATUS__` in `_APPROVE_SCRIPT`, replaced with
  `json.dumps([name.lower() for name in ignore_status_labels])`.
- Insert the JS after `const say = ...` and before `const current = ...`:
  ```js
  // Labels whose issues' status label is ignored; compared ignoring case
  const ignoreStatus = __IGNORE_STATUS__;
  const replaced = labels.find(l => ignoreStatus.includes(l.toLowerCase()));
  if (replaced) {
    await say(`⚠️ Not promoted: label ${replaced} replaces the status`);
    return;
  }
  ```
- `write_github_actions`: pass `get_ignore_status_label_names(labels_config)`.
- Regenerate the committed workflow with a scratch probe
  `.scratch/test_probe_1785_regen.py` that calls
  `write_github_actions(<repo root>, load_labels_config(get_labels_config_path()))`;
  run it with the pytest tool (`-p no:cacheprovider`), then delete it.
  `label-new-issues.yml` must come out unchanged.
- Replace the `approve-command.yml` block in both docs with the exact content of the
  regenerated file.

## ALGORITHM
```
names_json = json.dumps([n.lower() for n in ignore_status_labels])
script = _APPROVE_SCRIPT.replace("__PROMOTIONS__", promotions_json)
                        .replace("__IGNORE_STATUS__", names_json)
```

## DATA
YAML text; script line `const ignoreStatus = ["overview", "epic"];` for the bundled config.

## Tests (write first)
- names embedded lower-cased (`["overview", "epic"]` from `["Overview", "Epic"]`).
- script compares with `l.toLowerCase()` and contains the comment text
  `⚠️ Not promoted: label ${replaced} replaces the status`.
- the guard comes before `const current =` (index comparison).
- `write_github_actions` output embeds the bundled names.
- existing `test_committed_workflow_matches_generator` / `test_doc_contains_generator_output` pass.
