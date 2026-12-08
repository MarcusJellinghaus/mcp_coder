#!/usr/bin/env python3
"""Watch Jenkins builds and exit when something needs a look. Code: mcp_coder.jenkins_tools.watch.

Usage:
    python tools/jenkins_watch.py [--issue N [--repo NAME]] [--job PATH]
        [--interval SECONDS] [--idle MINUTES] [--stall MINUTES] [--report MINUTES]
        [--watch-only] [--output FILE] [--since MINUTES|HH:MM[:SS]]
    python tools/jenkins_watch.py --issues N|OWNER/REPO#N[,...] [--repo NAME]
        [--job PATH] [--interval SECONDS] [--idle MINUTES] [--stall MINUTES]
        [--report MINUTES] [--watch-only] [--output FILE] [--since MINUTES|HH:MM[:SS]]
    python tools/jenkins_watch.py --epic N [--issues OWNER/REPO#N[,...]] [--repo NAME]
        [--job PATH] [--interval SECONDS] [--idle MINUTES] [--stall MINUTES]
        [--report MINUTES] [--watch-only] [--output FILE] [--since MINUTES|HH:MM[:SS]]
    python tools/jenkins_watch.py --list [--issue N [--repo NAME]] [--job PATH]
    python tools/jenkins_watch.py --inspect BUILD_NUMBER... [--job PATH]
"""

from mcp_coder.jenkins_tools.watch_cli import run

if __name__ == "__main__":
    run()
