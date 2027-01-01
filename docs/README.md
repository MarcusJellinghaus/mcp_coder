# Documentation Index

Complete documentation for MCP Coder.

---

## User Documentation

### Quick Start

| Document | Description |
|----------|-------------|
| [CLI Reference](cli-reference.md) | All commands with examples |
| [CLI Command Details](cli-details.md) | Options and behaviour of `init`, `verify`, `check branch-status`, `check file-size` |
| [Repository Setup](repository-setup/README.md) | GitHub Actions, labels, MCP configuration |
| [Configuration Guide](configuration/config.md) | User config files and environment variables |

### Setup & Configuration

- **[Installation Guide](getting-started/installation.md)** - Install paths (PyPI, editable dev, pinned GitHub ref, CI / worker provisioning)
- **[Repository Setup](repository-setup/README.md)** - Complete guide for setting up repositories with MCP Coder workflows
- **[Configuration Guide](configuration/config.md)** - User configuration, environment variables, platform setup
- **[Toolkits](configuration/toolkits.md)** - Select and configure the toolkit that formats, checks and tests a repo; bindings; the mcp-tools-py and command toolkits
- **[Project Setup](configuration/setup.md)** - Declare a repo's setup steps in `[tool.mcp-coder.setup]`; `mcp-coder setup` runs them on every OS
- **[Project Config](configuration/project-config.md)** - Every `[tool.mcp-coder]` key: file, default, reader, and what happens on a problem
- **[Claude Code Configuration](configuration/claude-code.md)** - Installing Claude Code and the Windows launcher
- **[Copilot CLI Setup](repository-setup/copilot.md)** - GitHub Copilot CLI file compatibility and configuration
- **[Label Setup](getting-started/label-setup.md)** - Detailed GitHub workflow label configuration
- **[Optional Dependencies](configuration/optional-dependencies.md)** - Available pip extras for optional features

### Usage & Workflows

- **[CLI Reference](cli-reference.md)** - Complete command documentation with examples
- **[CLI Command Details](cli-details.md)** - Details that don't fit the CLI Reference
- **[Development Process](processes-prompts/development-process.md)** - Process overview, the hub and `/epic_run`; per-process docs hold details and prompt links
- **[Hub](hub/README.md)** - Window showing and driving the active work of all repos
- **[Coordinator and VSCodeClaude](coordinator-vscodeclaude.md)** - Unattended runs and interactive sessions
- **[Claude Code Cheat Sheet](processes-prompts/claude_cheat_sheet.md)** - Quick reference for slash commands
- **[GitHub Issue Workflow Matrix](https://htmlpreview.github.io/?https://github.com/MarcusJellinghaus/mcp_coder/blob/main/docs/processes-prompts/github_Issue_Workflow_Matrix.html)** - Visual workflow state diagram

---

## Technical Documentation

Developing MCP Coder itself: see [CONTRIBUTING.md](CONTRIBUTING.md).

### Architecture & Design

- **[Architecture Overview](architecture/architecture.md)** - System architecture and design decisions
- **[Workflows](architecture/workflows.md)** - Workflow scripts, steps and the workflow runtime
- **[Toolkit Interface](architecture/toolkit-interface.md)** - What mcp-coder does with a toolkit, and how to write one
- **[Logging](architecture/logging.md)** - Which log level to use for what, and the OUTPUT line shapes
- **[Architecture Enforcement](architecture/enforcement.md)** - Why the architecture rules are enforced mechanically
- **[Architecture Maintenance](architecture/architecture-maintenance.md)** - What belongs in the architecture overview and when to update it
- **[Dependency Graphs](architecture/dependencies/readme.md)** - Generated views of the import structure

### Testing & Quality

- **[Test Issues](tests/issues.md)** - Known test issues and resolutions
- **[Runtime Statistics](tests/runtime_statistics.md)** - Test performance data
- **[Runtime Statistics Review](tests/runtime-statistics-review-process.md)** - Process for reviewing test performance
- **[Slow Test Review](tests/slow-test-review-methodology.md)** - Methodology for optimizing slow tests

### iCoder (prototype)

- **[iCoder User Guide](iCoder.md)** - Interactive terminal chat: startup, slash commands, input
- **[iCoder TUI Reference](icoder/icoder.md)** - Status line, branch info and other interface details

### LLM Providers

- **[Copilot Response Structure](providers/copilot_response_structure.md)** - Copilot CLI JSONL format
