# review-implementation review log 1

## Round 1 — 2026-11-29

**Findings**:

`src/mcp_coder/install/project_setup.py:157` — low — `(project_dir / RECORD_PATH).unlink(missing_ok=True)` can raise `OSError` (e.g. `PermissionError`, or a directory at that path). `execute_setup` catches only `ValueError` and `SetupError`, so the user gets a traceback instead of the exit-1 error message. Wrap the call and raise `SetupError`.
`src/mcp_coder/install/setup_state.py:169` — low — When `.mcp-coder/setup.json` is not gitignored, setup only logs a warning and writes no record. `--check` then prints "No setup record" on every `claude.bat` / `claude.sh` launch, and the command it prints doesn't fix that. The `no_record` message never says the missing ignore rule is the cause.
`docs/configuration/setup.md:188` — low — The doc says `npm ls --all` catches a `node_modules` that "no longer matches the lockfile". The issue says it does not catch a lockfile change that stays within the declared ranges; only the input hashes catch that.

**Decisions**:

tasks

- In src/mcp_coder/install/project_setup.py:157, wrap `(project_dir / RECORD_PATH).unlink(missing_ok=True)` in a try/except OSError and raise SetupError with a message naming the record path, so execute_setup exits 1 with an error message rather than a traceback. Add a test that simulates the unlink failing and checks that SetupError is raised.
- In src/mcp_coder/install/setup_state.py near line 169, when no record exists because `.mcp-coder/setup.json` is not gitignored, the `no_record` result/message must say that the missing ignore rule is the cause and how to fix it (add the ignore rule). It must not only suggest the setup command, which does not resolve this case. Add a test for this message.
- In docs/configuration/setup.md:188, correct the claim about `npm ls --all`. State that it catches a `node_modules` that no longer satisfies the declared dependency ranges, but does not catch a lockfile change that stays within those ranges. Only the input hashes catch that.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-11-29

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
