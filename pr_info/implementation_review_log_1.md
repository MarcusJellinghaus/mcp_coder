# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

`src/mcp_coder/hub/core/diagnostics.py:176` — low — `clean` redacts by matching any mapping key against `SENSITIVE_KEY_PATTERNS`, and that includes keys made from data such as repo names in `repos`. A configured repo whose name contains `token`, `secret`, `credential` or `password` (e.g. `owner/credential-helper`) therefore has its whole `RepoState` replaced by `***` in the export, losing diagnosis data with no security gain. Fix: apply the key check only to field-name keys (dataclass, NamedTuple and settings keys), not to keys that come from repo, issue or column names.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/diagnostics.py (~line 176), restrict the SENSITIVE_KEY_PATTERNS redaction in `clean` to field-name keys (dataclass fields, NamedTuple fields and settings keys). Do not apply it to mapping keys that come from data, such as repo names in `repos` or issue and column names, so a repo named e.g. `owner/credential-helper` keeps its RepoState in the export. Values under real sensitive field names must still be redacted. Add a unit test that checks a repo key containing `credential`/`token` is not redacted and that a sensitive settings/field key still is.

**Changes**:

applied
applied

## Round 2 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
