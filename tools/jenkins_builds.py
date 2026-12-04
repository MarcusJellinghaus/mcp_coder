#!/usr/bin/env python3
"""List recent Jenkins builds across all jobs. Code: mcp_coder.jenkins_tools.builds.

Usage:
    python tools/jenkins_builds.py [--limit N] [--job PATH | --all-jobs] [--status a,b] [--name-pattern REGEX]
"""

import sys

from mcp_coder.jenkins_tools.builds import main

if __name__ == "__main__":
    sys.exit(main())
