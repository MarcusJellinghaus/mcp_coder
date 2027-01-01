# Hub

Design documents for `mcp-coder hub`, a PySide6 window that shows and drives active work across repos and replaces `mcp-coder vscodeclaude launch` / `status`; it can also do the work of the scheduled `mcp-coder coordinator --all` job, which stays (D-32).

| Document | Contents |
|---|---|
| [requirements.md](requirements.md) | Purpose, terms, what goes where, requirements (`R-nn`, `N-nn`) |
| [architecture.md](architecture.md) | Layers, core model, extension points, runtime, persistence, logging, testing |
| [data-model.md](data-model.md) | Reference for core types and fields: identity keys, entities, sources, layers, rules |
| [implementation-plan.md](implementation-plan.md) | Step IDs mapped to their GitHub issues |
| [mcp-workspace-improvements.md](mcp-workspace-improvements.md) | Changes needed in mcp-workspace (items `W-n`, steps `MW1`–`MW3`) |
| [open-decisions.md](open-decisions.md) | Decided questions (`D-nn`) |
| [watch-contract.md](watch-contract.md) | Contract of mcp-coder watch: modes, line formats, exit codes, deliberate differences (WX-nn), scenarios (WC-nn) |
| [data-inventory/](data-inventory/README.md) | Field-by-field analysis of sources, owners and gaps (snapshot) |

Status: design agreed. Work is tracked in epic [#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561) (label `hub`); the issues are the source of truth for scope.
