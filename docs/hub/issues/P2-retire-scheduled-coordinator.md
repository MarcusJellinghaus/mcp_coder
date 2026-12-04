<!--
title: Retire the scheduled coordinator job, or replace it with mcp-coder hub --headless
repo: MarcusJellinghaus/mcp_coder
labels: [refactor, Coordinate, Jenkins, documentation]
step: P2
depends_on: [F4]
blocks: []
-->

**Blocked by** {{F4}}. Part of epic {{EPIC}} (step P2, Phase 2).

## Purpose

After F4 the hub's Launch bot does the coordinator's job and shares a dispatch lock with it, so the Jenkins job that runs `mcp-coder coordinator --all` every minute is optional. This issue decides, from real use, whether bot work must also run while the hub is closed, and then either retires the job or replaces it with a headless hub.

## Scope

Today: Jenkins job built from AutoRunner `jenkins-jobs/vars/mcpCoderCoordinatorWindows.groovy` — `cron('* * * * *')`, `disableConcurrentBuilds()`, on `windows-agent`, runs `mcp-coder --log-level ${level} coordinator --all` in the shared `mcp-coder-dev` venv under `venvLockResource`. It holds an agent executor and a venv lock slot while it runs (`docs/repository-setup/jenkins.md`, Side effects). The CLI is `mcp-coder coordinator (--all | --repo NAME)`.

**Option A — retire the job.** Bot work runs only while the hub runs with Launch bot on.
- Disable the Jenkins job first, delete it after a period without issues.
- Keep `mcp-coder coordinator` as a manual / debugging command (logic in `workflows/coordinator` since G1), or remove the CLI too (D-01, D-93 allow it). Recommended: keep it; it is a thin wrapper and the fallback when the hub is down.
- Frees the executor and venv slot the coordinator holds every minute.

**Option B — `mcp-coder hub --headless`.** The engine without UI (possible by N-03): same pollers, Launch bot cycle, dispatch lock and log file; reads toggles from `hub.json`.
- B1 one cycle per call (`--headless --once`), scheduled by the existing Jenkins job instead of `coordinator --all` — little gain over today.
- B2 long-running process started at login (Windows scheduled task), not on Jenkins (it would hold an executor forever). Needs single-instance handling with the windowed hub (N-05): one process owns Launch bot.
- Adds a CLI flag, a no-Qt start path (must not import `hub.ui`), and docs.

**Decision input** (collect while F4 runs in "both" mode): how often bot work was needed while the hub was closed; double-dispatch-free operation under the shared lock; GitHub budget with both running (F14).

**To change, either option**:
- mcp_coder docs: `docs/cli-reference.md` (`coordinator` section), `docs/coordinator-vscodeclaude.md` (coordinator / PR-health parts), `docs/repository-setup/jenkins.md` (capacity gate, side effects, run length, error lines — written around a coordinator build every minute), `docs/configuration/config.md` (`[coordinator]`: `cache_refresh_minutes`, `dispatch_delay_seconds`).
- AutoRunner (companion issue there): `jenkins-jobs/vars/mcpCoderCoordinatorWindows.groovy`, `jenkins-jobs/README.md`, `jenkins-windows/README.md`, `jenkins-jobs/tests/test_library_resources.py`.
- Jenkins UI: the Coordinator job.

## Requirements covered

- R-63 three modes, reduced to the chosen one(s).
- Phase 2 removal (requirements §5, D-01, D-15): possibly the `mcp-coder coordinator` CLI.

## Out of scope

- The Launch bot cycle and dispatch lock: F4.
- vscodeclaude CLI: P1. `Overview` label: P3.

## Acceptance criteria

- [ ] Decision A / B1 / B2 recorded in this issue with the evidence above, and in `docs/hub/open-decisions.md`.
- [ ] A: Coordinator job disabled, then removed; docs describe the hub as the bot runner and `mcp-coder coordinator` as manual fallback (or its removal).
- [ ] B: `mcp-coder hub --headless` runs the bot cycle without PySide6 installed, honours the dispatch lock and single instance, logs like the hub; docs and job / scheduled-task setup updated.
- [ ] No double dispatch observed in the chosen setup; AutoRunner companion issue merged.

## Decisions

- D-01 decided: three modes in Phase 1; the CLI may go in Phase 2. Open here: A vs. B — decide at the time, from usage.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-63), `docs/hub/architecture.md` (§4 Concurrency with the CLI, §9 Phase 2), `docs/hub/open-decisions.md` (D-01, D-15, D-93), `docs/repository-setup/jenkins.md`.
- Reference project AutoRunner: `jenkins-jobs/vars/mcpCoderCoordinatorWindows.groovy`.
- Epic {{EPIC}}; depends on {{F4}} (Launch bot, dispatch lock).
