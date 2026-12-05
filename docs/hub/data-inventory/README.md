# Hub — data inventory

Field-by-field check of the data the hub needs against today's code: where each field comes from, what already produces and uses it, where it is cached, who writes it, and whether it exists, needs a change, or is missing. Input for deciding the final [data model](../data-model.md).

## Columns

| Column | Meaning |
|---|---|
| Field / Meaning / Type | What the field is; Python type incl. what `None` means. |
| Origin | GitHub or Jenkins API, console log, file, git, process list, config, or derived. |
| Produced today by | Function and `file:line` that reads or computes it today, or "none". |
| Used today by | Existing features that use it (coordinator, vscodeclaude, PR health, Jenkins watch, merge, skills). |
| Stored / cached | Issue cache, PR-health cache, Jenkins log cache, sessions file, `labels.json`, `config.toml`, `hub.json`, memory, none. |
| Written by | Who changes the underlying value. |
| Refresh & cost | When it is read, and how many requests. |
| Hub use | Requirement, step, column or rule that needs it. |
| Shown as / actions | Column, tooltip or detail; double-click, menu, inline button. |
| Status | Exists as is / exists, needs a change / missing (and which step adds it). |
| Relevance | Must (a Phase 1 requirement depends on it) / useful / unused (drop candidate). |
| Notes / risks | Anything surprising. |

Cells not verified in code are marked "(?)".

## Files

| Side | File | Rows |
|---|---|---|
| GitHub | [issue.md](issue.md) | 22 |
| GitHub | [status-label.md](status-label.md) | 24 |
| GitHub | [holds.md](holds.md) | 15 |
| GitHub | [links.md](links.md) | 15 |
| GitHub | [work-groups.md](work-groups.md) | 16 |
| GitHub | [repo.md](repo.md) | 22 |
| Runtime | [pr.md](pr.md) | 31 |
| Runtime | [jenkins.md](jenkins.md) | 28 |
| Runtime | [session.md](session.md) | 30 |
| Runtime | [row-view.md](row-view.md) | 17 |
| Runtime | [snapshot-footer.md](snapshot-footer.md) | 20 |
| Runtime | [hub-memory-and-settings.md](hub-memory-and-settings.md) | 27 |

Each file starts with its own summary. Findings folded into the data model or the steps (review round 2) are listed in a "Folded" line at the end of the summary; the rest are still open.
