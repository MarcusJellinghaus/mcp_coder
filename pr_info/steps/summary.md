# Summary: introduce the hub and `/epic_run` in the key docs (#2018)

## Goal

A reader of the key docs knows what the hub and `/epic_run` are, when to use them and where the
details are. The text describes the current situation only, no history.

## Architectural / design changes

None in the code: documentation only. One rule for the docs: each topic is explained in one place,
and the other pages link to it.

| Topic | Explained in | Other pages |
|---|---|---|
| The hub: overview, switches, Launch bot and Jenkins, three ways to run bot work | `docs/hub/README.md` | a sentence or a link |
| `/epic_run`: when to use it, where it stops; who starts the automated steps | `docs/processes-prompts/development-process.md` | a sentence or a link |

The existing `/epic_run` row in the cheat sheet stays as it is.

`docs/hub/README.md` changes role: from an index of design documents to the user overview of the
hub, with that index below it.

## Files

Modified:

- `docs/hub/README.md`
- `docs/processes-prompts/development-process.md`
- `docs/processes-prompts/claude_cheat_sheet.md`
- `README.md`
- `docs/README.md`

Created: none (apart from this plan in `pr_info/steps/`).

## Steps

- [Step 1](step_1.md): all five doc edits, one commit. They link to each other and share wording.

## Out of scope

- Other files in `docs/hub/` (#2053).
- Per-step process pages, `docs/getting-started/installation.md`, code changes.
