# Startup measurements (#1766)

Machine: Windows 10 (10.0.19045), Python 3.11.9 (Jenkins agent). Times: min of 3 fresh interpreters.
Module counts were identical in all 3 runs of each argv.

## Before
| argv | import mcp_coder (s) | cli.main own (s) | mcp_coder modules | cli.commands.* | workflows.* | third-party top-level |
|---|---|---|---|---|---|---|
| --version | 7.79 | 0.71 | 322 | 39 | 81 | 77 |
| --help | 8.05 | 0.72 | 322 | 39 | 81 | 77 |
| check file-size --help | 8.89 | 0.81 | 322 | 39 | 81 | 77 |

## After
(filled in by step 16)
