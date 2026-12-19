"""Issue analysis workflow (``analyse-issue``).

Analyses a GitHub issue, rewrites its body in the issue-conversation layout
(upper part for the user, original idea kept verbatim, lower part for the
LLM) and hands it back to the user with open questions.
"""

from .core import run_analyse_issue_workflow

__all__ = ["run_analyse_issue_workflow"]
