"""Step 4 adds the frame-first branch
(models A/B/C, intra-frame deny>allow, elevation-over-never with
``lifted_never``, and the frame x degrade / degrade x sandbox interactions).
"""

from __future__ import annotations

from mcp_coder.icoder.permissions import (
    Degraded,
    Frame,
    Layer,
    Matcher,
    PermissionConfig,
    PermissionFrame,
    Policy,
    resolve,
)
from tests.icoder._permissions_resolver_helpers import _rule


def _matcher(server: str, tool: str) -> Matcher:
    """Build a bare server/tool Matcher for a frame allow/deny list."""
    return Matcher(server=server, tool=tool)


# ======================================================================
# Step 4 — frame semantics
# ======================================================================


# --- Model A: base="inherit", allow, no deny ---


def test_model_a_declared_allow_elevates_to_always() -> None:
    """base='inherit' + allow-declared tool -> ALWAYS from the frame."""
    frame = PermissionFrame(base="inherit", allow=(_matcher("git", "commit"),))
    config = PermissionConfig(rules=(), default_policy=Policy.ALWAYS)

    decision = resolve("mcp__git__commit", None, frame, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Frame()
    assert decision.matched_rule is None
    assert decision.lifted_never is None


def test_model_a_undeclared_inherits_authored_never_from_config() -> None:
    """base='inherit' does not touch undeclared tools; an authored never applies."""
    frame = PermissionFrame(base="inherit", allow=(_matcher("git", "commit"),))
    authored = _rule("git", "push", Policy.NEVER, "user")
    config = PermissionConfig(rules=(authored,))

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Layer("user")
    assert decision.matched_rule is authored


# --- Model B: base="inherit", deny ---


def test_model_b_denied_tool_is_never_within_frame() -> None:
    """base='inherit' + deny-declared tool -> NEVER from the frame."""
    frame = PermissionFrame(base="inherit", deny=(_matcher("git", "push"),))
    config = PermissionConfig(rules=(), default_policy=Policy.ALWAYS)

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Frame()
    assert decision.matched_rule is None


def test_model_b_non_denied_tool_resolves_via_config() -> None:
    """A tool the frame does not deny falls through to the config path."""
    frame = PermissionFrame(base="inherit", deny=(_matcher("git", "push"),))
    allow = _rule("git", "commit", Policy.AFTER_APPROVAL, "project")
    config = PermissionConfig(rules=(allow,))

    decision = resolve("mcp__git__commit", None, frame, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Layer("project")
    assert decision.matched_rule is allow


# --- Model C: base="none" (sandbox) ---


def test_model_c_declared_tool_elevates_to_always() -> None:
    """base='none' + declared tool -> ALWAYS from the frame."""
    frame = PermissionFrame(base="none", allow=(_matcher("git", "commit"),))
    config = PermissionConfig(rules=(), default_policy=Policy.ALWAYS)

    decision = resolve("mcp__git__commit", None, frame, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Frame()
    assert decision.matched_rule is None


def test_model_c_undeclared_tool_is_never() -> None:
    """base='none' + undeclared tool -> NEVER (the sandbox denies by default)."""
    frame = PermissionFrame(base="none", allow=(_matcher("git", "commit"),))
    # Even a config rule that would allow the tool is sandboxed away.
    config = PermissionConfig(
        rules=(_rule("git", "push", Policy.ALWAYS, "user"),),
        default_policy=Policy.ALWAYS,
    )

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Frame()
    assert decision.matched_rule is None


def test_frame_none_is_config_only_regression() -> None:
    """frame=None resolves via the config path exactly as in Step 3."""
    rule = _rule("git", "commit", Policy.AFTER_APPROVAL, "user")
    config = PermissionConfig(rules=(rule,))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Layer("user")
    assert decision.matched_rule is rule


# --- Elevation over an authored never (lifted_never) ---


def test_frame_allow_elevates_over_config_never_records_lifted_never() -> None:
    """An allow-declared tool whose config base is never -> ALWAYS, lifted_never=NEVER."""
    frame = PermissionFrame(base="inherit", allow=(_matcher("git", "push"),))
    authored = _rule("git", "push", Policy.NEVER, "user")
    config = PermissionConfig(rules=(authored,))

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Frame()
    assert decision.matched_rule is None
    assert decision.lifted_never is Policy.NEVER


def test_frame_allow_over_non_never_base_leaves_lifted_never_none() -> None:
    """An allow-declared tool whose config base is not never -> lifted_never stays None."""
    frame = PermissionFrame(base="inherit", allow=(_matcher("git", "commit"),))
    authored = _rule("git", "commit", Policy.AFTER_APPROVAL, "user")
    config = PermissionConfig(rules=(authored,))

    decision = resolve("mcp__git__commit", None, frame, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.lifted_never is None


# --- Intra-frame precedence: deny beats allow (DC5) ---


def test_intra_frame_deny_beats_allow() -> None:
    """A tool present in both allow and deny -> NEVER (deny wins)."""
    tool = _matcher("git", "push")
    frame = PermissionFrame(base="inherit", allow=(tool,), deny=(tool,))
    config = PermissionConfig(rules=(), default_policy=Policy.ALWAYS)

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Frame()
    assert decision.matched_rule is None


# --- matched_rule is None on every frame-sourced decision (C2 biconditional) ---


def test_frame_sourced_decisions_have_no_matched_rule() -> None:
    """Every frame-governed decision carries source=Frame() and matched_rule=None."""
    tool = _matcher("git", "commit")
    denied = _matcher("git", "push")

    # Model A/C declared allow, model B deny, and allow elevation over a never.
    model_a = resolve(
        "mcp__git__commit",
        None,
        PermissionFrame(base="inherit", allow=(tool,)),
        PermissionConfig(rules=()),
    )
    model_b = resolve(
        "mcp__git__push",
        None,
        PermissionFrame(base="inherit", deny=(denied,)),
        PermissionConfig(rules=()),
    )
    model_c = resolve(
        "mcp__git__commit",
        None,
        PermissionFrame(base="none", allow=(tool,)),
        PermissionConfig(rules=()),
    )
    elevation = resolve(
        "mcp__git__push",
        None,
        PermissionFrame(base="inherit", allow=(denied,)),
        PermissionConfig(rules=(_rule("git", "push", Policy.NEVER, "user"),)),
    )

    for decision in (model_a, model_b, model_c, elevation):
        assert decision.source == Frame()
        assert decision.matched_rule is None


# --- Degrade x frame (F4): frame elevation beats degrade ---


def test_degrade_does_not_override_frame_declared_tool() -> None:
    """A degraded config still lets a frame-declared tool resolve to ALWAYS (F4)."""
    frame = PermissionFrame(base="inherit", allow=(_matcher("git", "commit"),))
    config = PermissionConfig(rules=(), degraded=True, errors=("boom",))

    decision = resolve("mcp__git__commit", None, frame, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Frame()
    assert decision.matched_rule is None


def test_degrade_forces_ask_for_non_frame_tool() -> None:
    """A non-declared tool under a degraded config falls through to ASK."""
    frame = PermissionFrame(base="inherit", allow=(_matcher("git", "commit"),))
    config = PermissionConfig(rules=(), degraded=True, errors=("boom",))

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Degraded(errors=("boom",))
    assert decision.matched_rule is None


def test_degrade_forces_ask_when_frame_is_none() -> None:
    """frame=None under a degraded config -> ASK (config-path degrade)."""
    config = PermissionConfig(rules=(), degraded=True, errors=("boom",))

    decision = resolve("mcp__git__push", None, None, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Degraded(errors=("boom",))


# --- Degrade masks base for lifted_never (Q3) ---


def test_degrade_masks_never_base_so_lifted_never_stays_none() -> None:
    """A degraded config masks a would-be never base: ALWAYS, lifted_never=None."""
    frame = PermissionFrame(base="inherit", allow=(_matcher("git", "push"),))
    authored = _rule("git", "push", Policy.NEVER, "user")
    config = PermissionConfig(rules=(authored,), degraded=True, errors=("boom",))

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Frame()
    assert decision.lifted_never is None


# --- Degrade x sandbox (decision #8): degrade loosens base="none" ---


def test_sandbox_undeclared_degraded_loosens_to_ask() -> None:
    """base='none' + undeclared tool + degraded -> ASK (degrade loosens the sandbox)."""
    frame = PermissionFrame(base="none", allow=(_matcher("git", "commit"),))
    config = PermissionConfig(rules=(), degraded=True, errors=("boom",))

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Degraded(errors=("boom",))
    assert decision.matched_rule is None


def test_sandbox_undeclared_healthy_is_never() -> None:
    """base='none' + undeclared tool + healthy config -> NEVER (regression pair)."""
    frame = PermissionFrame(base="none", allow=(_matcher("git", "commit"),))
    config = PermissionConfig(rules=())

    decision = resolve("mcp__git__push", None, frame, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Frame()
