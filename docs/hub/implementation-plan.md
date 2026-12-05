# Hub — implementation plan

The plan is the epic [MarcusJellinghaus/mcp_coder#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561): purpose, waves, shared files, requirement coverage, release condition. Each step is one issue with the label `hub`; the GitHub issues are the source of truth. The design docs refer to steps by ID; this table maps them to issues.

Step IDs: `G` groundwork, `MW` mcp-workspace (items `W-n` of [mcp-workspace-improvements.md](mcp-workspace-improvements.md)), `S` analysed-awaiting-blocker status, `H` hub core (`H1a`) and window (`H1b`), `F` hub features, `P` Phase 2 clean-up, `T` Phase 3 further features.

| Wave | Step | Issue | Depends on | Blocks |
|---|---|---|---|---|
| — | Epic | [mcp_coder#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561) | — | — |
| 0 | G0 | [mcp_coder#1562](https://github.com/MarcusJellinghaus/mcp_coder/issues/1562) | — | G1, H1a |
| 0 | G1 | [mcp_coder#1563](https://github.com/MarcusJellinghaus/mcp_coder/issues/1563) | G0 | F2, G6 |
| 0 | G2 | [mcp_coder#1564](https://github.com/MarcusJellinghaus/mcp_coder/issues/1564) | — | H1a |
| 0 | G3 | [mcp_coder#1565](https://github.com/MarcusJellinghaus/mcp_coder/issues/1565) | — | F3 |
| 0 | G4 | [mcp_coder#1566](https://github.com/MarcusJellinghaus/mcp_coder/issues/1566) | — | F5, P3 |
| 0 | G5 | [mcp_coder#1567](https://github.com/MarcusJellinghaus/mcp_coder/issues/1567) | — | F2 |
| 0 | MW1 | [mcp-workspace#450](https://github.com/MarcusJellinghaus/mcp-workspace/issues/450) | — | F2, F5, F7 |
| 0 | MW2 | [mcp-workspace#451](https://github.com/MarcusJellinghaus/mcp-workspace/issues/451) | — | H1b, G6 |
| 0 | MW3 | [mcp-workspace#452](https://github.com/MarcusJellinghaus/mcp-workspace/issues/452) | — | F10, F14 (F3 soft) |
| 0 | S1 | [mcp_coder#1568](https://github.com/MarcusJellinghaus/mcp_coder/issues/1568) | — | G6, F13 |
| 1 | H1a | [mcp_coder#1569](https://github.com/MarcusJellinghaus/mcp_coder/issues/1569) | G0, G2 | H1b, F1–F5, F7, F14, T1 |
| 1 | G6 | [mcp_coder#1570](https://github.com/MarcusJellinghaus/mcp_coder/issues/1570) | G1, MW2, S1 | F4, F13 |
| 2 | H1b | [mcp_coder#1571](https://github.com/MarcusJellinghaus/mcp_coder/issues/1571) | H1a, MW2 | F6, F8, F10, F11, F12, P1 |
| 2 | F1 | [mcp_coder#1572](https://github.com/MarcusJellinghaus/mcp_coder/issues/1572) | H1a | F13, P1 |
| 2 | F2 | [mcp_coder#1573](https://github.com/MarcusJellinghaus/mcp_coder/issues/1573) | H1a, G1, G5, MW1 | F10, F15 |
| 2 | F3 | [mcp_coder#1574](https://github.com/MarcusJellinghaus/mcp_coder/issues/1574) | H1a, G3 (MW3 soft) | F9, F11 |
| 2 | F4 | [mcp_coder#1575](https://github.com/MarcusJellinghaus/mcp_coder/issues/1575) | H1a, G6 | P2 |
| 2 | F5 | [mcp_coder#1576](https://github.com/MarcusJellinghaus/mcp_coder/issues/1576) | H1a, G4, MW1 | F13 |
| 2 | F7 | [mcp_coder#1577](https://github.com/MarcusJellinghaus/mcp_coder/issues/1577) | H1a, MW1 | — |
| 2 | F14 | [mcp_coder#1578](https://github.com/MarcusJellinghaus/mcp_coder/issues/1578) | H1a, MW3 | — |
| 3 | F6 | [mcp_coder#1579](https://github.com/MarcusJellinghaus/mcp_coder/issues/1579) | H1b | — |
| 3 | F8 | [mcp_coder#1580](https://github.com/MarcusJellinghaus/mcp_coder/issues/1580) | H1b | — |
| 3 | F12 | [mcp_coder#1581](https://github.com/MarcusJellinghaus/mcp_coder/issues/1581) | H1b | — |
| 3 | F9 | [mcp_coder#1582](https://github.com/MarcusJellinghaus/mcp_coder/issues/1582) | F3 | — |
| 3 | F10 | [mcp_coder#1583](https://github.com/MarcusJellinghaus/mcp_coder/issues/1583) | F2, MW3, H1b | — |
| 3 | F11 | [mcp_coder#1584](https://github.com/MarcusJellinghaus/mcp_coder/issues/1584) | F3, H1b | — |
| 3 | F13 | [mcp_coder#1585](https://github.com/MarcusJellinghaus/mcp_coder/issues/1585) | F1, F5, G6, S1 | — |
| 3 | F15 | [mcp_coder#1586](https://github.com/MarcusJellinghaus/mcp_coder/issues/1586) | F2 | — |
| Phase 2 | P1 | [mcp_coder#1587](https://github.com/MarcusJellinghaus/mcp_coder/issues/1587) | F1, H1b | — |
| Phase 2 | P2 | [mcp_coder#1588](https://github.com/MarcusJellinghaus/mcp_coder/issues/1588) | F4 | — |
| Phase 2 | P3 | [mcp_coder#1589](https://github.com/MarcusJellinghaus/mcp_coder/issues/1589) | G4 | — |
| Phase 3 | T1 | [mcp_coder#1590](https://github.com/MarcusJellinghaus/mcp_coder/issues/1590) | H1a | — |
| Phase 3 | — | not yet drafted | F1 | IDE / assistant setting (R-107, D-06) |

The hub counts as released when every Wave 0–3 step except F15 is merged.
