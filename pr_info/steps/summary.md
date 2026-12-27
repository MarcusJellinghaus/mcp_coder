# Summary: document that issues go through mcp-coder's own pipeline (#1737)

## Goal

Tell contributors, in a friendly way, that issues in this repository are
implemented through mcp-coder's own pipeline, so they should open issues
rather than PRs, and list the contributions that do help. Prevents cases like
#1735 (an external PR for #1722 that could not be merged).

## Architectural / design changes

None. This is a documentation-only change:

- No code, configuration, workflow, CI or test changes.
- `docs/CONTRIBUTING.md` gets a two-part structure: `## How to contribute`
  (for everyone) first, `## Developing MCP Coder` (the existing intro and
  link list, unchanged) second.
- `README.md` gets a short `## Contributing` section that only summarises the
  policy and links to `docs/CONTRIBUTING.md`. Details live in one place
  (CONTRIBUTING.md); security details stay in `SECURITY.md`.

## Constraints (from the issue)

- Don't promise that the pipeline picks up outside issues or comments (the
  coordinator skips untrusted issue bodies).
- Bug-report invitation must not cover security problems: those go privately
  via `SECURITY.md`.
- The PR policy names this repository as its scope, with no exceptions
  (typos and small docs fixes included).
- README links stay relative.
- No test or CI job checks these files: verify new links by reading the
  targets.
- Tone: friendly and appreciative, not restrictive. Model: the maintainer's
  closing comment on #1735.

## Files modified

| File | Change |
|---|---|
| `docs/CONTRIBUTING.md` | New `## How to contribute` section after the title; existing intro and links moved under a `## Developing MCP Coder` heading; the trailing security line moves into the bug-reports bullet |
| `README.md` | New `## Contributing` section just before `## Security and license`; existing Documentation bullet unchanged |

No files or folders are created (besides these plan files).

## Steps

1. `step_1.md` — restructure `docs/CONTRIBUTING.md`.
2. `step_2.md` — add `## Contributing` to `README.md` (links to step 1's content).

## Tests

No automated tests apply: the change is Markdown only and no test or CI job
reads these files. Verification is reading the link targets.
