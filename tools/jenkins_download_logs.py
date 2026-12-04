#!/usr/bin/env python3
"""Download console logs of recent Jenkins builds. Code: mcp_coder.jenkins_tools.download_logs.

Usage:
    python tools/jenkins_download_logs.py [--limit N] [--job PATH | --all-jobs] [--status a,b] [--name-pattern REGEX] [--outdir DIR]
"""

import sys

from mcp_coder.jenkins_tools.download_logs import main

if __name__ == "__main__":
    sys.exit(main())
