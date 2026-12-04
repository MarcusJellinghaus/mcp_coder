#!/usr/bin/env python3
"""Download the console log of one Jenkins build. Code: mcp_coder.jenkins_tools.download_log.

Usage:
    python tools/jenkins_download_log.py <job_path> <number> <output_file>
"""

import sys

from mcp_coder.jenkins_tools.download_log import main

if __name__ == "__main__":
    sys.exit(main())
