"""Samples of ``code --status`` output.

The samples are hand-written, not recorded on a Mac. Only the ``Window (...)``
line of a session window is quoted from real output; the process-list header
``CPU %  Mem MB  PID  Process`` and everything around these lines is unverified.
"""

SESSION_TITLE = "[#262 new] Missing functions, help for LL... - tableau-local-mcp"
PARENTHESES_TITLE = "[#7 review] Fix foo() and bar(x) (part 2) - my-repo"

PROCESS_LIST = (
    "CPU %\tMem MB\t   PID\tProcess\n"
    "    2\t   164\t   501\tcode main\n"
    "    0\t   380\t   512\twindow [1] (process-list-entry)\n"
    "    0\t    33\t   530\t  /usr/bin/tool --token=process-line-secret\n"
)

SESSION_WINDOWS_OUTPUT = (
    "Version:          Code 1.96.0\n"
    "OS Version:       Darwin arm64 24.1.0\n"
    "\n"
    f"{PROCESS_LIST}"
    "\n"
    "Workspace Stats: \n"
    f"|  Window ({SESSION_TITLE})\n"
    "|    Folder (tableau-local-mcp): 120 files\n"
    "|      File types: py(80) md(12)\n"
    f"|  Window ({PARENTHESES_TITLE})\n"
    "|    Folder (my-repo): 12 files\n"
)

NO_WINDOW_OUTPUT = (
    "Version:          Code 1.96.0\n"
    "OS Version:       Darwin arm64 24.1.0\n"
    "\n"
    f"{PROCESS_LIST}"
)

UNKNOWN_OUTPUT = "Warning: 'status' is not in the list of known options.\n"
