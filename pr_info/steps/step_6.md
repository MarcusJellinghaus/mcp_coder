# Step 6 — Registry replaces `command_catalog`; `get_help_text` moves to `cli/help.py`

## Goal
One data-only registry holds every command's display name, summary, kind and help category, in today's
parser order. `command_catalog.py` and `cli/commands/help.py` are deleted. Handler targets come in step 7.

## WHERE
- New: `src/mcp_coder/cli/registry.py`, `src/mcp_coder/cli/help.py`
- Deleted: `src/mcp_coder/cli/command_catalog.py`, `src/mcp_coder/cli/commands/help.py`
- Modified: `cli/main.py` (imports `get_help_text` from `.help`), `cli/parsers.py`, `cli/workflow_parsers.py`,
  `cli/interactive_parsers.py`, `cli/gh_parsers.py` (`help=` read from the registry)
- Tests: new `tests/cli/test_registry.py`; `tests/cli/commands/test_help.py` → `tests/cli/test_help.py`;
  `tests/cli/test_help_anti_drift.py`, `tests/cli/test_main.py`, `tests/docs/test_cli_reference.py`

## WHAT
```python
# cli/registry.py — imports only stdlib (dataclasses, typing)
@dataclass(frozen=True)
class CommandEntry:
    name: str                              # display name: "create-plan", "gh-tool merge-pr", "check"
    summary: str                           # leaf: help= / overview text; group: the group's help=
    kind: Literal["leaf", "group"] = "leaf"
    hidden: bool = False                   # only the "help" command

COMMANDS: tuple[CommandEntry, ...]         # today's create_parser() order, groups before their leaves
ENTRIES: dict[str, CommandEntry]           # {e.name: e for e in COMMANDS}
HELP_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...]   # today's COMMAND_CATEGORIES, same order

# cli/help.py
def get_help_text() -> str                 # today's _render_help, reading HELP_CATEGORIES + ENTRIES[name].summary
```

## DATA
`COMMANDS` order (= today's `create_parser()`): `help` (hidden, summary `""`), `init`, `install`, `setup`,
`verify`, `prompt`, `commit`, `implement`, `icoder`, `hub`, `rebase`, `create-plan`, `review-plan`,
`review-implementation`, `create-pr`, `fix-conflict`, `fix-ci`, `coordinator`,
`check` (group), `check branch-status`, `check file-size`,
`gh-tool` (group), `gh-tool get-base-branch`, `gh-tool define-labels`, `gh-tool issue-stats`,
`gh-tool checkout-issue-branch`, `gh-tool set-status`, `gh-tool merge-pr`,
`git-tool` (group), `git-tool compact-diff`, `config` (group), `config get`, `issue-timeline`,
`vscodeclaude` (group), `vscodeclaude launch`, `vscodeclaude status`.

Leaf summaries: copied verbatim from `COMMAND_DESCRIPTIONS`. Group summaries, verbatim from today's parsers:
- `check`: "Check commands for branch and code status verification"
- `gh-tool`: "GitHub tool commands"
- `git-tool`: "Git tool commands"
- `config`: "Read user config values"
- `vscodeclaude`: "Manage VSCode/Claude sessions for interactive workflow stages"

## HOW
- Parser files: replace `COMMAND_DESCRIPTIONS["x"]` with `ENTRIES["x"].summary`, and the group `help="…"`
  literals with `ENTRIES["<group>"].summary`. Import `from .registry import ENTRIES`.
- `cli/help.py` imports `from .. import __version__` and `from .registry import ENTRIES, HELP_CATEGORIES`.
  Output of `get_help_text()` is byte-identical to today's.
- `main.py`: `from .help import get_help_text` (stays top-level until step 7).

## Tests (first)
- `tests/cli/test_registry.py`:
  - names are unique; every leaf whose name has a space has its group entry earlier in `COMMANDS`;
  - exactly one hidden entry, `help`;
  - `HELP_CATEGORIES` titles are `SETUP`, `BACKGROUND DEVELOPMENT`, `INTERACTIVE DEVELOPMENT`, `TOOLS`, and
    lists every visible leaf exactly once and no group.
- `tests/cli/test_help.py`: today's `tests/cli/commands/test_help.py`, importing `get_help_text` from
  `mcp_coder.cli.help` and the category data from the registry.
- `tests/cli/test_help_anti_drift.py`: compare the `create_parser()` leaves with the registry's visible leaves
  (`{e.name: e.summary for e in COMMANDS if e.kind == "leaf" and not e.hidden}`) and `HELP_CATEGORIES`;
  derive `GROUP_NAMES` from the registry (now includes `config`).
- `tests/cli/test_main.py`, `tests/docs/test_cli_reference.py`: replace `COMMAND_DESCRIPTIONS` with the same
  visible-leaf mapping from the registry. Patches of `mcp_coder.cli.main.get_help_text` stay valid in this step.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement step 6 only: write
> `tests/cli/test_registry.py` and adapt the help / anti-drift / docs tests first, then add
> `src/mcp_coder/cli/registry.py` (fields `name`, `summary`, `kind`, `hidden` only) and `src/mcp_coder/cli/help.py`
> with `get_help_text`, point the parser files and `main.py` at them, and delete `command_catalog.py` and
> `cli/commands/help.py`. `mcp-coder --help` output and every `--help` text stay byte-identical.
