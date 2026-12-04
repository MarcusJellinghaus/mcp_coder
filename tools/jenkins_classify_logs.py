#!/usr/bin/env python3
"""Tag downloaded Jenkins console logs with known issue ids. Code: mcp_coder.jenkins_tools.classify_logs.

Workflow: ``tools/jenkins_issue_analysis.md``.

Usage:
    python tools/jenkins_classify_logs.py [--logdir DIR] [--patterns FILE]
"""

import sys
from pathlib import Path

from mcp_coder.jenkins_tools.classify_logs import main

if __name__ == "__main__":
    sys.exit(
        main(default_patterns=Path(__file__).with_name("jenkins_issue_patterns.toml"))
    )
