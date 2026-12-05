<!--
title: Retire the scheduled coordinator job, or keep it as the fallback when the hub is closed
repo: MarcusJellinghaus/mcp_coder
labels: [refactor, Coordinate, Jenkins, documentation]
step: P2
depends_on: [F4]
blocks: []
-->

**Blocked by** {{F4}}. Part of epic {{EPIC}} (step P2, Phase 2).

## Purpose

After F4 the hub's Launch bot does the coordinator's job and shares a dispatch lock with it, so the Jenkins job that runs `mcp-coder coordinator --all` every minute is optional. This issue decides, from real use, whether bot work must also run while the hub is closed, and then either retires the job or keeps it as that fallback. No new mode: no headless hub (D-27).

## Scope

Today: Jenkins job built from AutoRunner `jenkins-jobs/vars/mcpCoderCoordinatorWindows.groovy` — `cron('* * * * *')`, `disableConcurrentBuilds()`, on `windows-agent`, runs `mcp-coder --log-level ${level} coordinator --all` in the shared `mcp-coder-dev` venv under `venvLockResource`. It holds an agent executor and a venv lock slot while it runs (`docs/repository-setup/jenkins.md`, Side effects). The CLI is `mcp-coder coordinator (--all | --repo NAME)`.

**Option A — retire the job.** Bot work runs only while the hub runs with Launch bot on.
- Disable the Jenkins job first, delete it after a period without issues.
- Keep `mcp-coder coordinator` as a manual / debugging command (logic in `workflows/coordinator` since G1), or remove the CLI too (D-01, D-93 allow it). Recommended: keep it; it is a thin wrapper and the fallback when the hub is down.
- Frees the executor and venv slot the coordinator holds every minute.

**Option B — keep the job as the fallback.** It runs bot work while the hub is closed or Launch bot is off; with both running, G6's dispatch lock prevents double dispatch (R-63 "both" mode) — provided the Jenkins agent and the hub run as the same Windows user (D-29, checked in G6). The job dispatches every configured repo, whatever the hub's per-repo Launch bot toggles say (D-28).
- Jenkins' fit is the one-shot cycle, and `mcp-coder coordinator --all` already is that cycle — logic in `workflows/coordinator` since G1, the same code as the hub's Launch bot. No code change.

**Not an option — `mcp-coder hub --headless`** (D-27): a forever-running process fits Jenkins badly (holds an executor forever, unbounded console log, killed by a timeout, abort or agent restart with nothing to restart it); outside Jenkins it needs a service or Task Scheduler entry, i.e. new infrastructure. `--headless --once` would duplicate `coordinator --all`.

**Decision input** (collect while F4 runs in "both" mode): how often bot work was needed while the hub was closed; double-dispatch-free operation under the shared lock; GitHub budget with both running (F14).

**To change** (option A; for B only the docs that describe the modes):
- mcp_coder docs: `docs/cli-reference.md` (`coordinator` section), `docs/coordinator-vscodeclaude.md` (coordinator / PR-health parts), `docs/repository-setup/jenkins.md` (capacity gate, side effects, run length, error lines — written around a coordinator build every minute), `docs/configuration/config.md` (`[coordinator]`: `cache_refresh_minutes`, `dispatch_delay_seconds`).
- AutoRunner (companion issue there): `jenkins-jobs/vars/mcpCoderCoordinatorWindows.groovy`, `jenkins-jobs/README.md`, `jenkins-windows/README.md`, `jenkins-jobs/tests/test_library_resources.py`.
- Jenkins UI: the Coordinator job.

## Requirements covered

- R-63 three modes, reduced to the chosen one(s).
- Phase 2 removal (requirements §5, D-01, D-15): possibly the `mcp-coder coordinator` CLI.

## Out of scope

- The Launch bot cycle: F4; the dispatch lock: G6.
- vscodeclaude CLI: P1. `Overview` label: P3.

## Acceptance criteria

- [ ] Decision A / B recorded in this issue with the evidence above, and in `docs/hub/open-decisions.md`.
- [ ] A: Coordinator job disabled, then removed; docs describe the hub as the bot runner and `mcp-coder coordinator` as manual fallback (or its removal); AutoRunner companion issue merged.
- [ ] B: docs describe the job as the fallback for when the hub is closed, the dispatch lock that makes "both" safe (same Windows user), and that hub per-repo toggles don't limit the job; no new CLI mode.
- [ ] No double dispatch observed in the chosen setup.

## Decisions

- D-01 decided: three modes in Phase 1; the CLI may go in Phase 2. D-27 decided: no headless hub. Open here: A vs. B — decide at the time, from usage.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-63), `docs/hub/architecture.md` (§4 Concurrency with the CLI, §9 Phase 2), `docs/hub/open-decisions.md` (D-01, D-15, D-27, D-93), `docs/repository-setup/jenkins.md`.
- Reference project AutoRunner: `jenkins-jobs/vars/mcpCoderCoordinatorWindows.groovy`.
- Epic {{EPIC}}; depends on {{F4}} (Launch bot; G6's dispatch lock through it).
