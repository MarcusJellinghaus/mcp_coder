# Summary — #1511 docs: trusted_commenters needs the `[bot]` form for GitHub App bots

## Goal

Tell users which login form to put in `[github] trusted_commenters` for a GitHub App bot:
`<slug>[bot]` (e.g. `github-advanced-security[bot]`). A bare name such as
`github-advanced-security` trusts a *user account* of that name, not the bot.

Background: mcp-workspace#439 (merged) makes every source (REST and GraphQL) report bot
logins as `x[bot]`, so `<slug>[bot]` now matches everywhere and a bare bot name matches no bot.
The code fix lives in mcp-workspace; this issue is docs-only.

## Architectural / design changes

None. No behaviour, API, config schema, or test change:

- `trusted_commenters` stays a `FieldDef(list)` in `src/mcp_coder/utils/user_config.py`.
- The only source edit is text inside the `create_default_config` template string
  (one added comment line and a renamed placeholder). The key stays commented out.
- No new tests: the issue forbids test changes. The existing
  `tests/utils/test_user_config_create_default.py::test_create_default_config_has_trusted_commenters`
  already guards the two invariants the edit must keep (the literal `# trusted_commenters` and the
  key absent from the parsed `[github]` table).

## Wording (taken from the mcp-workspace README, "Commenter trust" / "GitHub configuration")

- Template comment line (code template and `config.md` template block, identical):
  `# List GitHub App bots as "<slug>[bot]"; a bare name trusts a user account`
- Placeholder rename: `your-ci-bot` → `your-ci-user` (a machine user takes no `[bot]`).
- Key table row sentence: "List GitHub App bots as `<slug>[bot]`, e.g.
  `github-advanced-security[bot]` for code scanning. A bare name such as
  `github-advanced-security` trusts a user account of that name. Matching is case-insensitive."

## Constraints

- The `[github]` part of the "Configuration Template" block in `docs/configuration/config.md`
  must match the `create_default_config` template string character for character (no test checks this).
  Drift elsewhere (repository section) is out of scope.
- In Markdown, keep `<slug>` and `x[bot]` inside backticks (bare `<slug>` renders as HTML;
  `[bot]` before `(...)` can become a link).
- Never write "every bot" / "all bots" end in `[bot]` (Copilot bots unverified). No Copilot caveat.
- No changelog (the repo has none). Other docs mentioning `trusted_commenters` stay unchanged.

## Files modified

| File | Change |
|------|--------|
| `src/mcp_coder/utils/user_config.py` | `create_default_config` template: add rule comment line, rename placeholder |
| `docs/configuration/config.md` | Template block (same edit), `trusted_commenters` table row, `[github]` TOML example |
| `docs/repository-setup/github.md` | "Bots and machine authors" bullet: `` `dependabot[bot]` `` |

No files or folders are created (besides these `pr_info/steps/` plan files).

## Steps

1. `step_1.md` — config template (code + `config.md`) and the `config.md` key table / TOML example.
2. `step_2.md` — `docs/repository-setup/github.md` dependabot login form.
