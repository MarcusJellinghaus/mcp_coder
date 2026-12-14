# Step 5 — Package docstring format for the 16 packages

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Add a test to `tests/test_package_structure.py` that reads the module list from
> `tach.toml` with `tomllib` and requires `Responsibility:` and `Not here:` sections in
> the docstring of every module that is a package (root `mcp_coder` and `tests`
> excluded). Run it (red), then rewrite the 16 package docstrings in the agreed format
> (green). Add the "Lives in" row to `docs/architecture/architecture-maintenance.md`.
> Change docstrings only, no code. One commit.

## WHERE

- Modify: `tests/test_package_structure.py`
- Modify (docstring only): `src/mcp_coder/<pkg>/__init__.py` for `checks`, `cli`,
  `config`, `hub`, `icoder`, `install`, `jenkins_operations`, `jenkins_tools`, `llm`,
  `prompts`, `services`, `toolkits`, `utils`, `workflow_steps`, `workflow_utils`,
  `workflows`
- Modify: `docs/architecture/architecture-maintenance.md`

## WHAT — test

```python
REPO_DIR: Path = Path(__file__).resolve().parents[1]

DOCSTRING_EXCLUDED: dict[str, str] = {
    "mcp_coder": "root docstring documents the public API",
    "tests": "test package, not source",
}
REQUIRED_SECTIONS: tuple[str, ...] = ("Responsibility:", "Not here:")

def test_tach_packages_have_responsibility_docstring() -> None: ...
```

## ALGORITHM

```
modules = tomllib.loads((REPO_DIR / "tach.toml").read_text(encoding="utf-8"))["modules"]
for m in modules: path = m["path"]; skip if path in DOCSTRING_EXCLUDED
    init = SRC_DIR / path.replace(".", "/") / "__init__.py"; skip if not init.exists()  # single-file module
    doc = ast.get_docstring(ast.parse(init.read_text(encoding="utf-8"))) or ""
    for section in REQUIRED_SECTIONS: if section not in doc -> failures.append(f"{path}: missing {section}")
assert not failures
```

## WHAT — docstring format

```
"""<One-line summary>.

Responsibility:
    What the package owns, in 2–5 lines.

Not here:
    - <thing that looks like it belongs> → `<package that owns it>`
"""
```

Rules:
- Must not contradict the responsibility table in `docs/architecture/architecture.md`.
- No dependency lists (they live in `tach.toml` / `.importlinter`).
- Free text after `Not here:` only for notes that protect code:
  `utils` (import-order note), `workflow_utils` (PEP 562 lazy-loading note).
- Drop component lists / examples repeating `__all__` (`jenkins_operations`:
  `Main Components:`, `Example:`, `Configuration:`; `llm`: the bullet list).
- `config/__init__.py`: drop the "load_mlflow_config moved …" comment; its content
  becomes a `Not here:` entry.
- `install`: keep "idempotent, never blocks on user input" in `Responsibility:`; the
  "Python packages only, staging `.mcp.json` / `.claude/` is the caller's job" scope
  note becomes a `Not here:` entry.

Content guide (refine wording, keep the meaning):

| Package | Responsibility (gist) | Not here |
|---------|----------------------|----------|
| `checks` | High-level checks behind CLI subcommands, reused by workflows: branch status, CI policy, file sizes | composed CI/rebase steps → `workflow_steps`; git/GitHub calls → `mcp_workspace_git` / `mcp_workspace_github` |
| `cli` | Argument parsing and command routing for `mcp-coder`; thin commands, one per file | workflow logic → `workflows` / `workflow_steps`; hub window → `hub`; interactive chat → `icoder` |
| `config` | Foundation config data: label definitions (`labels.json`), workflow mapping, MLflow config type, TOML helpers; no internal dependencies | reading the user config file → `utils.user_config`; loading MLflow config → `utils.mlflow_config_loader` |
| `hub` | PySide6 window behind `mcp-coder hub` over all active issues; `hub.core` UI-free engine and registries, `hub.ui` the only PySide6 importer | anything from `cli` (never imported); label/workflow logic → `workflows`, `workflow_steps`; Jenkins API → `jenkins_operations` |
| `icoder` | Interactive terminal chat; logic in Textual-free `icoder.core`, UI a thin shell | LLM providers and streaming → `llm`; branch info → `services` |
| `install` | Provisions a target environment for `mcp-coder install`; backs `mcp-coder setup` (`project_setup`, `setup_state`); idempotent, never blocks | staging non-package files (`.mcp.json`, `.claude/`) → the caller; loading `[tool.mcp-coder.setup]` → `utils.setup_config` |
| `jenkins_operations` | Jenkins API client: start jobs, status, queue, builds; independent of git/GitHub | command-line front-ends → `jenkins_tools`; deciding what to dispatch → `workflows.coordinator` |
| `jenkins_tools` | Command-line front-ends for Jenkins (build listing, log download, classifier, watcher) | Jenkins API logic → `jenkins_operations`; launcher scripts → `tools/jenkins_*.py` |
| `llm` | One interface over Claude Code CLI, Copilot CLI and LangChain; streaming, formatting, session storage, logging of LLM calls | prompt templates → `prompts` / `prompt_manager`; subprocess primitives → `utils.subprocess_runner` |
| `prompts` | Shipped prompt files and loading of the system/project prompts configured in `pyproject.toml` | looking up a template by name → `prompt_manager`; sending prompts → `llm` |
| `services` | Read-only data services for state shared across interfaces (branch info, issue timeline) | writing state (labels, commits) → `workflow_utils` / `workflow_steps`; UI widgets → `icoder`, `hub` |
| `toolkits` | Toolkits shipped with mcp-coder (`command`); import only `utils` shims; reached through entry points | toolkit contract → `utils.toolkit`; resolving `argv[0]` for core → `utils.executable` |
| `utils` | Technical helpers and shims for shared libraries (subprocess, logging, user config, toolkit contract, fs) | git/GitHub operations → `mcp_workspace_git` / `mcp_workspace_github`; workflow helpers → `workflow_utils`; config data → `config` |
| `workflow_steps` | Workflow-agnostic composed steps: commit/push, rebase, CI polling and fixes, merge, PR description, prerequisites | per-workflow orchestration → `workflows`; primitives → `workflow_utils`, `checks` |
| `workflow_utils` | Primitives for workflows: task tracker, label transitions, failure handling, commit messages, base branch, issue trust, rate limits | composed steps → `workflow_steps`; workflow orchestration → `workflows` |
| `workflows` | One subpackage per workflow; each owns its labels, config and failure categories | reusable steps → `workflow_steps`; primitives → `workflow_utils`, `checks`, `services`; argument parsing → `cli` |

## WHAT — doc row

In the "Lives in" table of `docs/architecture/architecture-maintenance.md`, add after
"What a module does":

```
| What a package owns and what does not belong there | its package docstring (`Responsibility:` / `Not here:`), enforced by `tests/test_package_structure.py` |
```

## DATA

`failures: list[str]`, one `"<module path>: missing <section>"` per gap.

## Done when

- The new test passes for all 16 packages; a new `tach.toml` package module without the
  sections fails it.
- Only docstrings (and the one `config` comment) changed in `src/`.
- The project's checks pass.
