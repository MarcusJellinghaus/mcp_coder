"""Shared, workflow-agnostic composed steps.

Responsibility:
    The middle tier between workflows and primitives: commit/push, rebase,
    CI polling and fixes, merge, PR description, prerequisites.

Not here:
    - per-workflow orchestration → `workflows`
    - primitives → `workflow_utils`, `checks`
"""
