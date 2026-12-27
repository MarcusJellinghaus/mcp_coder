# Contributing to MCP Coder

## How to contribute

Thank you for your interest in MCP Coder! These contributions help most:

- **Bug reports**, ideally with reproduction steps. Security problems are the
  exception: report them privately as described in [SECURITY.md](../SECURITY.md),
  not as a public issue.
- **Ideas and feedback**, as new issues or comments on existing ones.
- **Reports from using MCP Coder on your own projects**: what worked, what
  didn't.

MCP Coder is developed with MCP Coder, and that is how the tool is tested and
improved:

- **Issues are implemented through mcp-coder's own pipeline, with the
  maintainer reviewing at the gates. Please don't start on an implementation.**
  The pipeline runs refine → plan → plan review → implement → code review →
  PR → merge ([Development Process](processes-prompts/development-process.md)).
- So please open an issue instead of a pull request, also for typos and small
  docs fixes. This applies to this repository.

The maintainer reads new issues and comments first; the automated workflows
don't act on them until then (see [SECURITY.md](../SECURITY.md)).

## Developing MCP Coder

MCP Coder is developed with MCP Coder: work starts from an issue and follows the
[Development Process](processes-prompts/development-process.md). The repo rules for the LLM
(tools, checks, commits) are in [`.claude/CLAUDE.md`](../.claude/CLAUDE.md).

Specific to this repo:

- **Running your local source:** [Environments](environments/environments.md#special-case-mcp-coder-working-on-itself), [Installation](getting-started/installation.md)
- **Checks and CI:** [Quality and Security Checks](repository-setup/quality-and-security-checks.md)
- **Moving code, splitting large files:** [Safe Refactoring Guide](processes-prompts/refactoring-guide.md)
- **Keeping the architecture overview current:** [Architecture Maintenance](architecture/architecture-maintenance.md)
- **Slow or flaky tests:** [Slow Test Review](tests/slow-test-review-methodology.md)
- **Maintainer-only scripts (mlflow, Jenkins logs, local reinstall):** [Internal files](repository-setup/internal.md)
