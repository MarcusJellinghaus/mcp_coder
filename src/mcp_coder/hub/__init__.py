"""Hub window behind `mcp-coder hub`: one view over all active issues.

Responsibility:
    The PySide6 window over all active issues. `hub.core` is the UI-free
    engine with its registries (extension points); `hub.ui` is the only
    PySide6 importer.

Not here:
    - anything from `cli` (never imported)
    - label / workflow logic → `workflows`, `workflow_steps`
    - Jenkins API → `jenkins_operations`
"""
