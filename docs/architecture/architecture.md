# MCP Coder Architecture

Overview following the [arc42](https://arc42.org) structure. It holds what stays true while the code changes: purpose, structure, rules, and the reasons behind them. For module and function detail, read the code and its docstrings. Rules are enforced by tooling, see [enforcement.md](enforcement.md).

---

## 1. Introduction and Goals

`mcp-coder` is a CLI and workflow orchestrator for LLM sessions. It drives a GitHub issue from planning through implementation and review to a pull request. The LLM does the creative work; mcp-coder owns the process around it. The label-driven workflow itself is language-agnostic: `implement` runs checks, tests and formatting through the bindings of the configured toolkit (`mcp-tools-py` for Python, `command` for other stacks). Project setup runs the steps the target repo declares in `[tool.mcp-coder.setup]` (default: a Python install). GitHub is the only supported forge.

**Quality goals**

1. **Safe to change with partial context.** An LLM (or human) editing one module cannot break the architecture by accident; boundaries fail in CI.
2. **Open to other LLMs.** Claude Code is the primary backend and the one the workflows are exercised with. Copilot CLI and LangChain providers (OpenAI, Gemini, Anthropic API, Ollama) sit behind the same interface so that others can be adopted without touching callers.
3. **Reproducible automation.** Workflows run the same locally, on a build server and in headless sessions.
4. **Humans decide at the gates.** Plan and code review are explicit approval points. Automated review is optional and config-gated.

**Stakeholders:** developers using the workflow, the LLM acting as worker, and teams automating issue handling.

---

## 2. Constraints

- Python 3.11+; Claude Code CLI is the expected backend. Copilot CLI or a LangChain backend can replace it.
- GitHub only. Issues, labels, PRs and CI status are GitHub concepts reached through `mcp-workspace`; GitLab and others are not supported, and there is no forge abstraction beyond the shim.
- Target repos declare their setup steps in `[tool.mcp-coder.setup]`, and `mcp-coder setup` runs them; without the table a repo with a `pyproject.toml` gets the `python` built-in ([Project setup](../configuration/setup.md)). The `implement` workflow runs checks, tests and formatting through the bindings of the configured toolkit (required; `mcp-tools-py` for Python, installed by the `python` extra). With the Python toolkit the LLM runs the same tools and the import-layer checks through `mcp-tools-py`; the `command` toolkit gives it exact `Bash(...)` grants instead. `mcp-coder install` provisions a Python venv. The setup guides separate general files from Python-only ones ([repository-setup](../repository-setup/README.md)), which is where other languages would plug in.
- Git and GitHub access goes through the external `mcp-workspace` package; code-quality tools are reached through the configured toolkit. Shared subprocess, logging and redaction helpers, line-ending and path-containment helpers, and the toolkit contract come from `mcp-coder-utils`. All three are reached only through local shim modules.
- GitHub labels are the workflow state machine, so the label set is a hard dependency. See [Development Process](../processes-prompts/development-process.md).
- Dependency versions and tool configuration live in `pyproject.toml`.

---

## 3. Context and Scope

```
┌────────┐   ┌────────────┐   ┌──────────────────┐   ┌─────────────────┐
│ GitHub │◄─►│ mcp-coder  │◄─►│ LLM backend      │◄─►│ MCP servers     │
│ issues │   │ orchestra- │   │ Claude Code      │   │ mcp-workspace   │
│ labels │   │ tion       │   │ (+ other LLMs)   │   │ mcp-tools-py    │
│ PRs    │   │            │   │                  │   │                 │
└────────┘   └────────────┘   └──────────────────┘   └─────────────────┘
```

- **GitHub** triggers work (status labels) and receives results (comments, labels, PRs).
- **mcp-coder** decides what runs next, prepares context and records results.
- **The LLM backend** reasons and writes: plans, code, reviews, PR text. Today that is Claude Code; other providers are supported through the same interface.
- **MCP servers** give the LLM file access and, with the Python toolkit, quality checks; the `command` toolkit grants exact `Bash(...)` commands instead. The LLM talks to them directly; mcp-coder configures them and, for checks, tests and formatting, runs the same tools itself through the toolkit bindings.
- **Target repos** are the repositories mcp-coder works on. mcp-coder is installed once and pointed at them with `--project-dir`; it is not part of their code. A target repo supplies its own `.mcp.json` and `.claude/`, declares its setup steps in `pyproject.toml` or `mcp-coder.toml` (and, for Python, install extras and sibling pins in `pyproject.toml`), and carries the status labels. `mcp-coder init` deploys skills, agents and the knowledge base into it. The contract is checked at launch; see [repository-setup](../repository-setup/README.md#target-repo-contracts). This file doubles as a model: `/implementation_review` expects each target repo to have its own `docs/architecture/architecture.md`.

---

## 4. Solution Strategy

- **Label-driven state machine.** The issue's `status-NN:*` label is the only workflow state. It selects the workflow to run; the workflow moves the label on success or failure, so no local state decides what happens next. Labels are defined in `src/mcp_coder/config/labels.json` and synced with `mcp-coder gh-tool define-labels`. That file also sets each label's `/approve` target (`promotes_to`) and marks which labels are failures. Three families:
  - **Main flow (01-10):** created → planning → implementing → PR created, with in-progress labels (03, 06, 09) and `f` failure variants.
  - **Optional bot review (14, 17):** used only when automated review is enabled.
  - **PR health (71-74, 81-84, 91):** the coordinator checks open PRs on every run while the executor job has capacity and routes conflicts, failing CI, code-scanning alerts and review comments back to a workflow or a human.

  Diagram and per-label behaviour: [Development Process](../processes-prompts/development-process.md). Setup: [Label Setup](../getting-started/label-setup.md).
- **Orchestrator vs. worker.** mcp-coder supplies context and consumes results; the LLM creates content and uses tools. The orchestrator also verifies the LLM's work itself instead of trusting it. Today `implement` runs the `implement_task` binding after each task and the `implement_final` binding after the last one, each with a capped LLM fix loop, and the final one is a gate. The commit step runs the formatter (`format_code`, on by default), and `rebase` runs the checks after the rebase, with a baseline at the pre-rebase commit only for a request that has findings. All of these go through [the bindings of the configured toolkit](../configuration/toolkits.md#bindings) (`[tool.mcp-coder.toolkit]`). The LLM also runs the toolkit's checks during each task, as its prompt tells it to. See [toolkits](../configuration/toolkits.md) and the [toolkit interface](toolkit-interface.md).
- **One LLM interface, Claude Code first.** Callers use `llm.interface`; provider specifics stay in `llm/providers/`. Claude Code is the primary provider and drives the design (project-dir anchoring, session logs, MCP configuration). Other providers are kept working behind the same interface but are less exercised.
- **Thin top, reusable bottom.** Workflows only sequence; composed steps and primitives sit below and are shared (see section 5).
- **Architecture is enforced, not just described.** Layers, sibling independence and library wrappers are CI checks.
- **Missing extras never break import or the default path.** A feature selected without its extra (a LangChain backend) raises with an install hint naming the extra; MLflow logging falls back silently.
- **Anchor the LLM subprocess to `project_dir`.** Claude Code finds `CLAUDE.md` by walking up from its working directory and reads `.claude/settings*.json` from that directory only, and no flag overrides that. So the working directory decides whose rules the agent obeys. On a build server the shell sits in the tool environment, not the checkout, and runs picked up a stale project's rules (#1113). The subprocess therefore starts in `project_dir`; other layouts are supported explicitly through `--project-dir`, `--mcp-config` and `--settings`. Same pattern as #977 and #981. Trade-off: a project can no longer inherit a `.mcp.json` from a shared workspace through cwd discovery. Each run reports which instruction files it found and warns when none lies inside `project_dir`. The response store follows the project too: `prompt` and iCoder write and read `<project_dir>/.mcp-coder/responses`, and `--continue-session` only picks a response of the current provider. Claude CLI session facts (probe #1134, CLI 2.1.236): `--resume` keeps the session id, `--fork-session` creates a new one; an id not found in the current folder is searched for on the whole machine (since CLI 2.1.223), so sessions are not tied to a folder; an unknown id is an error (exit 1), not a silent new session.

---

## 5. Building Block View

Dependencies point downward only: a band may import the bands below it, never above.

```mermaid
flowchart TD
    A["<b>Entry points</b><br/>cli, icoder, hub"]
    B["<b>Orchestration</b><br/>workflows, workflow_steps, workflow_utils, checks, services"]
    C["<b>LLM and prompts</b><br/>llm, prompt_manager, prompts, install"]
    D["<b>Infrastructure</b><br/>utils and the shims to external packages"]
    E["<b>Foundation</b><br/>config, constants"]

    A --> B --> C --> D --> E
```

Inside the orchestration band the order is also fixed: `workflows` on top, then `workflow_steps`, then the primitives (`workflow_utils`, `checks`, `services`). The exact layer order is the `layered_architecture` contract in [`.importlinter`](../../.importlinter), with the layers in [`tach.toml`](../../tach.toml).

| Block | Responsibility |
|-------|----------------|
| `cli` | Argument parsing and command routing. `cli/registry.py` lists every command; a command is one registry entry plus one module with `configure_<name>(parser)` and its handler. Commands are thin. |
| `icoder` | Interactive terminal chat. Logic lives in a Textual-free core; the UI is a thin shell, which keeps it testable. |
| `hub` | PySide6 window over all active issues. `hub.core` is UI-free (engine, extension points); `hub.ui` is the only `PySide6` importer. Never imports `cli`. |
| `workflows` | `implement`, `create_plan`, `create_pr`, `fix_ci`, `fix_conflict`, `pr_health`, `review`, `vscodeclaude`, `coordinator`. Each owns its labels, config and failure categories. Layering inside a workflow (script, steps, runtime): [workflows.md](workflows.md). |
| `workflow_steps`, `workflow_utils`, `checks`, `services` | Reusable pieces under the workflows. Primitives never import upward. `workflow_steps/merge_check.py` holds the shared merge check and merge attempt used by auto-merge, the hub merge actions and `gh-tool merge-pr`; the check refuses an unresolved review thread, a standing changes-requested review and an unreadable review state. The bot's auto-merge for `create_pr`, `fix_ci` and `fix_conflict` is `workflow_steps/merge.py` (check → attempt → rebase once, outcome labels and comment fields) plus `workflow_steps/merge_finish.py` (`finish_auto_merge`, and the `auto_merge_after_fix` step `fix_ci` / `fix_conflict` end with). |
| `llm` | One interface over Claude Code CLI (primary), Copilot CLI and LangChain. Owns streaming, session storage and logging of LLM calls. |
| `prompts`, `prompt_manager` | Prompt templates and the system and project prompts layered on them. |
| `install` | Provisions a target environment for `mcp-coder install`. Reads policy from the target's `pyproject.toml`. `install/project_setup.py` backs `mcp-coder setup`: runs the declared steps in order, the `python` built-in in-process through `install()`, and fails on files setup changed. `install/setup_state.py` owns the setup record `.mcp-coder/setup.json` and `setup --check`. |
| `utils` | Technical helpers and shims for shared libraries. `utils/setup_config.py` loads `[tool.mcp-coder.setup]`; `utils/executable.py` resolves `argv[0]` for the command toolkit, `mcp-coder setup` and `verify`, so core never imports `toolkits`. |
| shims | Single entry points to external packages: `mcp_workspace_git`, `mcp_workspace_github`; for mcp-coder-utils `utils/subprocess_runner`, `utils/subprocess_streaming`, `utils/log_utils`, `utils/toolkit` (toolkit contract), `utils/toolkit_contract` (toolkit contract check), `utils/user_app_data`, `utils/verify_render` (status-check render primitives) and `utils/fs` (line endings, path containment). |
| `toolkits` | Toolkits shipped with mcp-coder (`command`). tach `tools` layer, depends only on `mcp_coder.utils`. The `toolkits_isolation` contracts in `.importlinter` forbid core imports; core reaches them only through the `mcp_coder.toolkits` entry points. |
| `config`, `constants` | Foundation. No internal dependencies. |

### CLI commands

- **Lazy loading:** command modules are imported only by dispatch (`registry.load`), never at the top of `main.py`, `pipeline.py` or another command module.
- **Adding a command:** one `CommandEntry` in `cli/registry.py` (in parser order, and in a `HELP_CATEGORIES` list if visible) plus one module under `cli/commands/`.
- **Pipeline:** `cli/pipeline.py` owns the log level, logging setup (incl. the Jenkins JSONL log), traffic-log context, truststore, the "subcommand required" message of groups and the error boundaries (CLI and workflow).
- **Context:** `cli/context.py` resolves the workflow commands' `CommandContext`: project dir, startup log line, crash logging (`enable_crash_logging`), Claude cwd, LLM provider, MCP config, settings, issue flags and `--auto-merge`. The pipeline calls it only for entries with a `context`.
- **Guard:** `tests/cli/test_startup_imports.py` checks that `--version`, `--help` and a light command load no other command module and no `mcp_coder.workflows` module. `--version` and `check file-size --help` also load no LangChain or vendor SDK (`langchain_core`, `google.genai`, `openai`, `anthropic`, `httpx`), and `--version` doesn't load `mcp_workspace.checks.branch_status`.

Before / after startup numbers: [cli_startup.md](cli_startup.md)

### LangChain model layer

- **Modules:** 15 modules in `src/mcp_coder/llm/providers/langchain/` form the model layer: the four `*_backend` modules, `_models`, `_setup`, `_http`, `_exceptions`, `_errors_404`, `_usage`, `_preflight`, `_config_diagnostics`, `_messages`, `_provider_checks`, `_product`. The rest of the package (`__init__`, `agent`, `_mcp_tools`, `mcp_manager`, `approval_bridge`, `permission_bridge`, `verification`, `_config_source`, `_text`, `_agent_mode`, `_entry`, `_agent_events`, `_turn_clock`, `_thread_stream`) is mcp_coder glue: config loading, session storage, MCP.
- **Boundary:** from mcp_coder the layer imports only `llm.types`, `utils.config_hints` and `utils.log_utils`. It receives its config as an argument (`_create_chat_model(config)`, `check_provider(config)`). Enforced by the two `langchain_model_layer*` contracts in [`.importlinter`](../../.importlinter).
- **Product texts:** every product-specific user-facing text lives in `_product.py`.
- **Downstream copy:** agent-workbench copies the layer unchanged, replaces `_product.py`, and rewrites the `token_fingerprint` import to `mcp_coder_utils.redaction`.
- **Rule:** keep the layer self-contained, so extracting it into a shared package later is a move.

For module and function detail, read the module docstrings and the code. Each module's first docstring line states its responsibility.

---

## 6. Runtime View

The default path through the issue lifecycle. Each step is one workflow run, triggered by a label. With `auto_review_plan` / `auto_review_implementation` on, an automated review runs between steps. Label names and failure branches: [Development Process](../processes-prompts/development-process.md).

1. **Plan.** `create-plan` reads the issue and codebase through the LLM, posts the plan, and moves to plan review.
2. **Implement.** After plan approval, `implement` loops over plan tasks: the LLM edits and runs checks, mcp-coder formats, commits and pushes, and after the last task runs the final checks and tests as a gate. An agent that cannot verify its work writes `pr_info/.blocked.txt` and the run fails to a blocked label.
3. **Pull request.** After code approval, `create-pr` writes the PR, checks mergeability and waits for CI. `fix-conflict` and `fix-ci` handle the failure branches.
4. **Review feedback.** PR comments, conflicts and failing CI route back to an interactive or automated session.

A project can be driven from any directory with `--project-dir`; see the execution-context decision in section 4.

---

## 7. Deployment View

- **Developer machine.** `mcp-coder` runs in its own tool environment; the target project has its own `.venv`, `.claude/` and `.mcp.json`. User settings are in `~/.mcp_coder/config.toml`.
- **Automated runs (coordinator + Jenkins).** Jenkins is an executor, not a build server. The infrastructure (Jenkins master, agents, job definitions as a shared library) lives outside this repository. The two meet at the job parameters.
  - A coordinator job runs `mcp-coder coordinator --all` every minute; on a low GitHub budget or a rate-limit pause the run skips itself, so it slows down as the hub does (shared rules in `workflow_utils/rate_budget.py`). It collects the issues in a trigger label of all repos into one list (reverse pipeline order) and starts the executor job once per issue while the job has capacity (no build waiting for an agent), with a delay between starts, passing a `COMMAND` script generated from a template in mcp-coder.
  - The executor job checks out the repo and runs the `COMMAND`, which is one workflow call such as `mcp-coder implement --project-dir <checkout>`. Templates first run `mcp-coder setup` on the checkout: on Linux for every workflow except create-pr, on Windows for every workflow. A watchdog step in the template moves the issue to a failure label if the run died without setting one, so issues cannot sit at an in-progress label.
  - **Two environments.** A shared *tool* environment holds mcp-coder and the MCP servers. Each job also gets the project's dependencies inside the checkout (for Python, a *project* venv). The shell sits in the tool environment, the checkout elsewhere, so `--project-dir` is always explicit. See [environments](../environments/environments.md).
  - A separate job rebuilds the tool environment. Jenkins lockable resources keep it from running while executors use that environment.
  - Agents are Windows or container-based. Jenkins-side permissions and credentials: [jenkins.md](../repository-setup/jenkins.md).
- **Interactive sessions (VSCodeClaude).** `mcp-coder vscodeclaude launch` opens VS Code with a Claude session for issues that need human action. `mcp-coder setup` sets up the project before the session env is built.
- **Provisioning.** `mcp-coder install` creates `<target>/.venv` and installs mcp-coder from git, PyPI or a local checkout. `mcp-coder setup` sets up a target repo by its declared steps ([Project setup](../configuration/setup.md)); every launcher calls only that command, so setup changes land in mcp-coder. Staging `.mcp.json` and `.claude/` is the caller's job.
- **Release to other users.** Publishing a GitHub release triggers a workflow that builds the package (version from git tags via setuptools-scm) and publishes it to PyPI through trusted publishing, then attaches signed artifacts to the release. Users install with `pip` or `uv`; extras such as `langchain` are optional.

Setup details: [repository-setup](../repository-setup/README.md), [environments](../environments/environments.md), [coordinator and VSCodeClaude](../coordinator-vscodeclaude.md).

---

## 8. Crosscutting Concepts

- **Boundaries and shims.** One module owns each external library, and git and GitHub are reached only through shims. Why and how: [enforcement.md](enforcement.md).
- **Logging.** Set up centrally. INFO is reserved for workflow status; LLM request, response and error detail is DEBUG. Each Claude run is also captured as an NDJSON session log for post-mortems.
- **Configuration.** User settings in `~/.mcp_coder/config.toml`, project rules in `.claude/CLAUDE.md`. Secrets come from the environment, never from committed files. See [config](../configuration/config.md).
- **Sessions.** The Claude CLI stores sessions itself and resumes them by id from any folder. LangChain history is stored locally by mcp-coder and guarded: resuming an unknown session id is an error, never a silent blank conversation. A turn that stored nothing returns no session id, and callers must handle that.
- **Optional features.** LangChain backends, MLflow and the Python toolkit are extras; the TUI (`textual`) is core. Absent extras must not break import or the default path; a backend selected without its extra raises with an install hint naming the extra. See [optional dependencies](../configuration/optional-dependencies.md).
- **MLflow tracking.** When enabled in `config.toml`, every LLM call made through `llm.interface` is logged to MLflow (duration, tokens, cost, model, branch, full conversation). Because the hook sits in the interface, it covers all providers. The logger falls back silently if MLflow is missing. `mcp-coder verify` reports its state. Details: [MLflow integration](../configuration/mlflow-integration.md).
- **Quality gates.** mypy, ruff and pytest must pass after every change, run through the MCP tools (the changed modules' tests while working, the full unit suite once before finishing). pylint runs in CI on every push; it is not part of the local gates. The CI matrix runs each check as an independent job. What runs where: [Quality and Security Checks](../repository-setup/quality-and-security-checks.md).
- **Testing.** Fast unit tests are the default. Tests that need real git, network, auth or a TUI carry a pytest marker and are excluded locally. Markers and their meaning are defined in `pyproject.toml`. The unit tier stays in-process, with fakes at every boundary. A test that starts a real process or uses another repo's real code gets a `<boundary>_integration` marker. Exception: fresh-interpreter import/startup guards (`tests/test_module_imports.py`, `tests/cli/test_startup_imports.py`) stay in the unit tier. Test performance tracking: [docs/tests](../tests/runtime_statistics.md).
- **Refactoring.** Move code without changing logic, in small steps: [Safe Refactoring Guide](../processes-prompts/refactoring-guide.md).

---

## 9. Dependency Graphs

The diagram in section 5 shows the allowed layering. Generated graphs live in [dependencies/](dependencies/readme.md): a tach diagram of the declared dependencies and a pydeps graph of the actual imports. They are visualisations only; the rules are enforced as described in [enforcement.md](enforcement.md).
