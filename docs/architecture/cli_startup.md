# CLI startup cost (#1766)

Machine: Windows 10 (10.0.19045), Python 3.11.9 (Jenkins agent). Times: min of 3 fresh interpreters.
Module counts were identical in all 3 runs of each argv.

## Before
| argv | import mcp_coder (s) | cli.main own (s) | mcp_coder modules | cli.commands.* | workflows.* | third-party top-level |
|---|---|---|---|---|---|---|
| --version | 7.79 | 0.71 | 322 | 39 | 81 | 77 |
| --help | 8.05 | 0.72 | 322 | 39 | 81 | 77 |
| check file-size --help | 8.89 | 0.81 | 322 | 39 | 81 | 77 |

## After
| argv | import mcp_coder (s) | cli.main own (s) | mcp_coder modules | cli.commands.* | workflows.* | third-party top-level |
|---|---|---|---|---|---|---|
| --version | 7.76 | 0.01 | 90 | 0 | 0 | 62 |
| --help | 6.83 | 0.01 | 92 | 0 | 0 | 63 |
| check file-size --help | 7.07 | 0.01 | 97 | 1 | 0 | 66 |

The full startup gain needs #1545: `import mcp_coder` itself still dominates.
