"""Read-only data services for state shared across interfaces.

Responsibility:
    Read-only data services for state that several interfaces show: branch
    info, issue timeline.

Not here:
    - writing state (labels, commits) → `workflow_utils` / `workflow_steps`
    - UI widgets → `icoder`, `hub`
"""
