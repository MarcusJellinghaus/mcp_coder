# Step 6 — `/analyse` GitHub Action generator and `define-labels` flag

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only.
Write the tests first, then the code. Run the project's checks for the changed modules. One commit.

## Goal

`mcp-coder gh-tool define-labels --generate-github-actions` writes
`.github/workflows/analyse-command.yml` next to `approve-command.yml`, only when
`issue_conversation` is on for the repo in this machine's config. With the flag off and the
file present, it leaves the file alone and logs one neutral note. The file is not committed in
this repository.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/definition.py`
- `src/mcp_coder/cli/commands/define_labels_actions.py`
- `src/mcp_coder/cli/commands/define_labels.py`
- Tests: `tests/workflows/analyse_issue/test_definition.py`,
  `tests/cli/commands/test_define_labels_actions.py`, new
  `tests/cli/commands/test_define_labels_flag.py` (no new tests in `test_define_labels.py`:
  size gate; only the `get_repo_flag` patch below)

## WHAT

```python
# definition.py (next to BUSY_LABEL_ID; use QUEUED_LABEL_ID inside ACCEPTED_LABEL_IDS too)
QUEUED_LABEL_ID = "issue_analysis_bot"

COMMAND_SOURCE_LABEL_IDS: tuple[str, ...] = tuple(
    i for i in ACCEPTED_LABEL_IDS if i not in (QUEUED_LABEL_ID, BUSY_LABEL_ID)
)
"""Status label IDs `/analyse` accepts: a run's start statuses except queued and running."""

# define_labels_actions.py
def _command_yml(name: str, job: str, command: str, step: str, script: str) -> str:
    """Return a comment-command workflow: header (trigger, gate) plus the indented script."""

def generate_approve_command_yml(promotions, ignore_status_labels=()) -> str:  # now uses _command_yml
def generate_analyse_command_yml(
    sources: Sequence[str], target: str, ignore_status_labels: Sequence[str] = ()
) -> str:
def write_github_actions(
    project_dir: Path, labels_config: dict[str, Any], dry_run: bool = False,
    issue_conversation: bool = False,
) -> list[str]:
```

## ALGORITHM

`_command_yml` holds today's approve header with `name`, job id, `command` (in the comment line
and in `contains(github.event.comment.body, '<command>')`) and step name as parameters; the
author-association gate is unchanged. `generate_approve_command_yml` must produce byte-identical
output (`name="Approve Command"`, `job="handle-approve"`, `command="/approve"`,
`step="Handle approve command"`).

`_ANALYSE_SCRIPT` (raw string; `__SOURCES__`, `__TARGET__`, `__IGNORE_STATUS__` replaced with
one-line JSON, like `_APPROVE_SCRIPT`):
```
if (context.payload.comment.body.trim() !== '/analyse') return;   // exact match; pre-filter also hits /analyse_auto
read the issue fresh: github.rest.issues.get -> labels (names); not the event copy (avoids two status labels)
replaced = label in ignoreStatus (case-insensitive) -> say "⚠️ Not started: label X replaces the status"; return
current = first of sources on the issue; none -> say "⚠️ Cannot start the analysis. The issue must have one of these statuses: <list> Current labels: <status labels or none>"; return
removeLabel(current).catch(() => {}); addLabels([target])
say one line: "✅ Status set to `<target>` (from `<current>`): the bot starts the analysis."
```
`blocked` / `wait` are not in `ignoreStatus`, so such issues get the label and wait, as with
`/approve`; `Epic` is refused.

`write_github_actions`:
```
files = {label-new-issues.yml: ..., approve-command.yml: ...}   # unchanged
analyse = workflows_dir / "analyse-command.yml"
if issue_conversation:
    id_to_name = build_label_lookups(labels_config)["id_to_name"]
    files[analyse] = generate_analyse_command_yml(
        [id_to_name[i] for i in COMMAND_SOURCE_LABEL_IDS], id_to_name[QUEUED_LABEL_ID],
        get_ignore_status_label_names(labels_config))
elif analyse.exists():
    logger.log(OUTPUT, "%s left unchanged: issue_conversation is not on for this repository "
               "in this machine's config. Delete it if you switched the feature off.", analyse)
... existing dry-run / write loop
```

`execute_define_labels`: when `gen_actions`, pass
`issue_conversation=get_repo_flag(project_dir, "issue_conversation")`.

## HOW

- `define_labels_actions` imports `COMMAND_SOURCE_LABEL_IDS`, `QUEUED_LABEL_ID` from
  `mcp_coder.workflows.analyse_issue.definition` (cli → workflows is allowed),
  `build_label_lookups` from `config.label_config`, `OUTPUT` from `utils.log_utils`.
- `define_labels.py` imports `get_repo_flag` from `...utils.repo_config`.
- Help text in `configure_define_labels` (epilog and `--generate-github-actions` help): also
  `analyse-command.yml` when `issue_conversation` is on. Module docstring of
  `define_labels_actions.py` likewise.
- `get_repo_flag` returns False for "off" and for "no matching section"; the note is worded to
  fit both.

## Tests (write first)

`test_definition.py`: `COMMAND_SOURCE_LABEL_IDS` equals `ACCEPTED_LABEL_IDS` without
`issue_analysis_bot` and `issue_analysing`; every ID exists in the bundled `labels.json`.

`test_define_labels_actions.py` (new classes; helper `_analyse_script(content)` parsing
`jobs["handle-analyse"]["steps"][0]["with"]["script"]`):
- Valid YAML, `name == "Analyse Command"`, `issue_comment` trigger, `permissions == {}`, job
  permissions `{"issues": "write"}`, `if` contains `'/analyse'` and the OWNER/MEMBER/COLLABORATOR gate.
- Script: exact match `!== '/analyse'`; `issues.get` before `const current`; sources, target and
  lower-cased ignore list embedded as JSON; refusal and success texts; no `${{`.
- Add `analyse-command.yml` (generated with sample sources) to the parametrised hardening tests
  (empty top-level permissions, SHA-pinned `uses:`): add it to `_generated_workflows()` **and**
  to the hard-coded `@pytest.mark.parametrize("name", [...])` lists of
  `test_top_level_permissions_empty` and `test_uses_sha_pinned` (around lines 353 and 359).
  Those lists don't read the helper's keys, so updating only `_generated_workflows()` adds no
  coverage.
- `write_github_actions`: default writes 2 files, no `analyse-command.yml`;
  `issue_conversation=True` writes 3, with the bundled label names
  (`status-01:created` … `status-11f-mcp:…`; target `status-11:issue-analysis-bot`);
  flag off + existing file → file unchanged, note logged; dry run with the flag → path listed,
  nothing written.
- Consistency: `test_committed_analyse_workflow_matches_generator` — if
  `REPO_ROOT/.github/workflows/analyse-command.yml` exists, it equals the generator output with
  the flag on; else `pytest.skip`. Do **not** add it to `_WORKFLOW_NAMES`.
- The existing approve tests and the committed-file / doc consistency tests must pass unchanged
  (proves the header refactor is byte-identical).

New `test_define_labels_flag.py`: run `execute_define_labels` with `--generate-github-actions`,
patching `mcp_coder.cli.commands.define_labels.get_repo_flag` and `...define_labels.write_github_actions`
(and the label sync, as the existing define-labels tests do). Parametrise the flag over
`True` / `False` and assert `get_repo_flag` was called with `(project_dir, "issue_conversation")`
and `write_github_actions` received `issue_conversation=<that value>`.

`tests/cli/commands/test_define_labels.py`: the existing `--all` test (lines 554–607) must also
patch `mcp_coder.cli.commands.define_labels.get_repo_flag` (one decorator), so it does not read the
git remote or the user's `config.toml`.

## DATA

`write_github_actions` returns the written (or would-be-written) paths: 2, or 3 with the flag.
