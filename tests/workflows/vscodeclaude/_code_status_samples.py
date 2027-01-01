"""Samples of ``code --status`` output.

Recorded on a Mac with VS Code 1.151.1 (macOS, arm64): one with session windows
open, one from an instance without any project folder open. Layout, column
widths, order of the sections and the numbers are as recorded. Shortened, and
with private text replaced: the GPU feature list, most processes, process names
outside VS Code, folder names, every window title but ``SESSION_TITLE``, and the
crash reporter id. ``PARENTHESES_TITLE``, ``process-list-entry`` and
``process-line-secret`` are made up for the tests.
"""

SESSION_TITLE = "[#262 new] Missing functions, help for LL... - tableau-local-mcp"
PARENTHESES_TITLE = "[#7 review] Fix foo() and bar(x) (part 2) - my-repo"

SYSTEM_INFO = (
    "\n"
    "Version:          Code 1.151.1 "
    "(5333c1dd678257d8b3d71cbd683e0923ad2d3d0d, 2026-12-19T00:41:15Z)\n"
    "OS Version:       Darwin arm64 27.2.0\n"
    "CPUs:             Apple A18 Pro (6 x 2400)\n"
    "Memory (System):  8.00GB (0.13GB free)\n"
    "Load (avg):       5, 3, 2\n"
    "VM:               0%\n"
    "Screen Reader:    no\n"
    "Process Argv:     --crash-reporter-id 00000000-0000-0000-0000-000000000000\n"
    "GPU Status:       2d_canvas:                              enabled\n"
    "\n"
)

SESSION_WINDOWS_OUTPUT = (
    f"{SYSTEM_INFO}"
    "CPU %\tMem MB\t   PID\tProcess\n"
    "    2\t7036874418\t 96708\tcode\n"
    "    3\t3518437209\t 96712\t   gpu-process\n"
    "    0\t1407374884\t 96713\t   utility-network-service\n"
    "    0\t5629499534\t 96716\twindow [2] (process-list-entry)\n"
    "    0\t2111062325\t 96737\tshared-process\n"
    "    0\t     0\t 53499\t     /usr/bin/tool --token=process-line-secret\n"
    "    0\t2111062325\t 96741\textension-host [2]\n"
    "\n"
    "Workspace Stats: \n"
    f"|  Window ({SESSION_TITLE})\n"
    f"|  Window ({PARENTHESES_TITLE})\n"
    "|    Folder (tableau-local-mcp_262): 5161 files\n"
    "|      File types: py(2899) pyi(828) so(323) h(117) c(95) txt(84) md(67)\n"
    "|                  typed(56) json(35) pxi(26) other(631)\n"
    "|      Conf files: claude-skills-dir(25) github-actions(3) claude.md(1)\n"
    "|                  claude-settings-local(1) tasks.json(1)\n"
    "|    Folder (my-repo): more than 20000 files\n"
    "|      File types: py(8184) pyi(5672) png(1220) qml(1120) pyc(340) qm(314)\n"
    "\n"
    "\n"
)

NO_WINDOW_OUTPUT = (
    f"{SYSTEM_INFO}"
    "CPU %\tMem MB\t   PID\tProcess\n"
    "    0\t9851624185\t 73555\tcode\n"
    "    1\t5629499534\t 73560\t   gpu-process\n"
    "    0\t3518437209\t 73561\t   utility-network-service\n"
    "    1\t10555311627\t 73566\twindow [1] (process-list-entry)\n"
    "    0\t7740561860\t 73603\tshared-process\n"
    "    0\t4925812092\t 73604\tfile-watcher [1]\n"
    "    0\t7036874418\t 73606\textension-host [1]\n"
    "\n"
    "\n"
)

UNKNOWN_OUTPUT = "Warning: 'status' is not in the list of known options.\n"
