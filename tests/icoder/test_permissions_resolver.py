"""Tests for the iCoder permission resolver (Step 3, TDD).

Step 3 exercises ``mcp_coder.icoder.permissions.resolver.resolve`` on the
``frame=None`` config path: config rule precedence — specificity (primary) ->
``never`` -> personal layers (``local``/``runtime``) -> ``ask>allow`` -> layer
order -> declaration order — plus the default
fallback and the fail-closed degrade path.
``args`` is intentionally passed and intentionally unread in M2.
"""

from __future__ import annotations

from mcp_coder.icoder.permissions import (
    WILDCARD,
    Decision,
    Default,
    Degraded,
    Layer,
    PermissionConfig,
    Policy,
    resolve,
)
from tests.icoder._permissions_resolver_helpers import _rule

# --- Equal-specificity policy precedence: never > ask > allow ---


def test_equal_specificity_never_beats_ask_and_allow() -> None:
    """Same-specificity rules resolve to NEVER over AFTER_APPROVAL over ALWAYS."""
    allow = _rule("git", "commit", Policy.ALWAYS, "user")
    ask = _rule("git", "commit", Policy.AFTER_APPROVAL, "user")
    never = _rule("git", "commit", Policy.NEVER, "user")
    config = PermissionConfig(rules=(allow, ask, never))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.matched_rule is never


def test_equal_specificity_ask_beats_allow() -> None:
    """With only allow + ask at equal specificity, AFTER_APPROVAL wins.

    Both rules are in layer ``user``, so the personal bit is equal and
    ``Policy.rank`` decides. This does not pin ask-over-allow across layers —
    see ``test_local_allow_beats_project_ask_at_equal_specificity``.
    """
    allow = _rule("git", "commit", Policy.ALWAYS, "user")
    ask = _rule("git", "commit", Policy.AFTER_APPROVAL, "user")
    config = PermissionConfig(rules=(allow, ask))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.matched_rule is ask


# --- Specificity primary (beats policy rank) ---


def test_specific_tool_beats_server_wildcard() -> None:
    """A concrete-tool rule outranks a server-wildcard rule on the same server."""
    specific = _rule("git", "commit", Policy.ALWAYS, "user")
    broad = _rule("git", WILDCARD, Policy.NEVER, "user")
    config = PermissionConfig(rules=(broad, specific))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.matched_rule is specific


def test_specific_always_beats_broad_ask() -> None:
    """A specific ``always`` beats a broad (server-wildcard) ``ask`` — specificity first."""
    specific = _rule("git", "commit", Policy.ALWAYS, "user")
    broad = _rule("git", WILDCARD, Policy.AFTER_APPROVAL, "user")
    config = PermissionConfig(rules=(broad, specific))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.matched_rule is specific
    assert decision.lifted_never is None


# --- Layering: equal specificity + equal policy -> later layer wins ---


def test_later_layer_wins_at_equal_specificity_and_policy() -> None:
    """user -> project -> local -> runtime: the latest layer wins the tie."""
    user = _rule("git", "commit", Policy.ALWAYS, "user")
    project = _rule("git", "commit", Policy.ALWAYS, "project")
    local = _rule("git", "commit", Policy.ALWAYS, "local")
    runtime = _rule("git", "commit", Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(user, project, local, runtime))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.matched_rule is runtime
    assert decision.source == Layer("runtime")


# --- Declaration order: full tie -> earlier-declared rule wins ---


def test_declaration_order_breaks_full_tie() -> None:
    """Equal specificity, policy, and layer -> the earlier-declared rule wins."""
    first = _rule("git", "commit", Policy.ALWAYS, "user")
    second = _rule("git", "commit", Policy.ALWAYS, "user")
    config = PermissionConfig(rules=(first, second))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.matched_rule is first


# --- Wildcards ---


def test_server_wildcard_matches_all_tools_of_that_server() -> None:
    """``mcp__git__*`` matches any tool of server ``git``."""
    wild = _rule("git", WILDCARD, Policy.NEVER, "user")
    config = PermissionConfig(rules=(wild,))

    decision = resolve("mcp__git__push", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.matched_rule is wild


def test_wildcard_of_other_server_falls_through_to_default() -> None:
    """A tool of a different server does not match -> default fallback."""
    wild = _rule("git", WILDCARD, Policy.NEVER, "user")
    config = PermissionConfig(rules=(wild,), default_policy=Policy.ALWAYS)

    decision = resolve("mcp__fs__read", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Default()
    assert decision.matched_rule is None


# --- Default fallback ---


def test_default_policy_unset_maps_to_always() -> None:
    """No match + ``default_policy=None`` -> ALWAYS (mapping lives in resolver)."""
    config = PermissionConfig(rules=(), default_policy=None)

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Default()
    assert decision.matched_rule is None


def test_explicit_default_policy_never_is_honoured() -> None:
    """No match + explicit ``default_policy=NEVER`` -> NEVER."""
    config = PermissionConfig(rules=(), default_policy=Policy.NEVER)

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Default()
    assert decision.matched_rule is None


# --- Degrade (non-frame): fail-closed -> ASK ---


def test_degraded_config_forces_ask_even_when_a_rule_matches() -> None:
    """A degraded config forces the whole config path to ASK (fail-closed)."""
    match = _rule("git", "commit", Policy.ALWAYS, "user")
    config = PermissionConfig(
        rules=(match,),
        degraded=True,
        errors=("boom",),
    )

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Degraded(errors=("boom",))
    assert decision.matched_rule is None


# --- after-approval is truthful (not pre-collapsed) ---


def test_ask_rule_returns_after_approval_not_collapsed() -> None:
    """An ``ask`` rule resolves to the true AFTER_APPROVAL policy."""
    ask = _rule("git", "commit", Policy.AFTER_APPROVAL, "user")
    config = PermissionConfig(rules=(ask,))

    decision = resolve("mcp__git__commit", None, None, config)

    assert isinstance(decision, Decision)
    assert decision.policy is Policy.AFTER_APPROVAL


# --- origin provenance hook ---


def test_matched_rule_reports_matcher_origin_when_set() -> None:
    """When the matched rule's matcher has an origin Rule, that origin is reported."""
    origin = _rule("git", "commit", Policy.ALWAYS, "user")
    matched = _rule("git", "commit", Policy.ALWAYS, "user", origin=origin)
    config = PermissionConfig(rules=(matched,))

    decision = resolve("mcp__git__commit", None, None, config)

    assert decision.matched_rule is origin


def test_args_are_ignored_on_config_path() -> None:
    """``args`` is accepted but unread in M2: it does not affect the decision."""
    rule = _rule("git", "commit", Policy.NEVER, "user")
    config = PermissionConfig(rules=(rule,))

    with_args = resolve("mcp__git__commit", {"message": "x"}, None, config)
    without_args = resolve("mcp__git__commit", None, None, config)

    assert with_args == without_args
    assert with_args.policy is Policy.NEVER


# ======================================================================
# Step 5 — the ``runtime`` layer is its own top-priority stage (R14)
# ======================================================================


def test_runtime_grant_beats_authored_ask_at_equal_specificity() -> None:
    """A runtime ``always`` beats an authored ``ask`` on the same matcher (R14).

    Under the 6-key ``_rule_sort_key`` this would pass even if the R14 runtime
    stage were deleted: the personal bit lifts ``runtime`` over an authored
    ``ask`` on its own. The only regression cover for the stage itself is
    ``test_broad_runtime_grant_beats_more_specific_authored_ask``.
    """
    authored = _rule("s", "t", Policy.AFTER_APPROVAL, "project")
    runtime = _rule("s", "t", Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(authored, runtime))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Layer("runtime")
    assert decision.matched_rule is runtime


def test_broad_runtime_grant_beats_more_specific_authored_ask() -> None:
    """The runtime group is consulted before the specificity contest."""
    authored = _rule("s", "t", Policy.AFTER_APPROVAL, "project")
    runtime = _rule("s", WILDCARD, Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(authored, runtime))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Layer("runtime")
    assert decision.matched_rule is runtime


def test_broad_runtime_grant_does_not_shadow_specific_authored_never() -> None:
    """The widening is bounded: a broad runtime ``always`` loses to a specific never."""
    authored = _rule("s", "t", Policy.NEVER, "project")
    runtime = _rule("s", WILDCARD, Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(authored, runtime))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Layer("project")
    assert decision.matched_rule is authored


def test_runtime_grant_loses_to_authored_never_at_equal_specificity() -> None:
    """Equal specificity + an authored never -> the ordinary contest, NEVER wins."""
    authored = _rule("s", "t", Policy.NEVER, "project")
    runtime = _rule("s", "t", Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(authored, runtime))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.matched_rule is authored


def test_more_specific_runtime_grant_beats_broader_authored_never() -> None:
    """Documented residual: a strictly more specific runtime rule still wins."""
    authored = _rule("s", WILDCARD, Policy.NEVER, "project")
    runtime = _rule("s", "t", Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(authored, runtime))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Layer("runtime")
    assert decision.matched_rule is runtime


def test_bound_reads_the_winning_authored_rule_not_any_authored_never() -> None:
    """A broad never plus a specific ask: the ask wins authored, so the bound is off."""
    broad_never = _rule("s", WILDCARD, Policy.NEVER, "project")
    specific_ask = _rule("s", "t", Policy.AFTER_APPROVAL, "project")
    runtime = _rule("s", "t", Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(broad_never, specific_ask, runtime))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Layer("runtime")
    assert decision.matched_rule is runtime


def test_runtime_rules_contest_among_themselves_normally() -> None:
    """Within the runtime group the ordinary 6-key contest still applies."""
    broad = _rule("s", WILDCARD, Policy.AFTER_APPROVAL, "runtime")
    specific = _rule("s", "t", Policy.ALWAYS, "runtime")
    config = PermissionConfig(rules=(broad, specific))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Layer("runtime")
    assert decision.matched_rule is specific


def test_no_runtime_rules_leaves_authored_precedence_unchanged() -> None:
    """With no runtime rules the config path behaves exactly as before."""
    allow = _rule("s", "t", Policy.ALWAYS, "user")
    ask = _rule("s", "t", Policy.AFTER_APPROVAL, "project")
    broad_never = _rule("s", WILDCARD, Policy.NEVER, "local")
    config = PermissionConfig(rules=(allow, ask, broad_never))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Layer("project")
    assert decision.matched_rule is ask


# ======================================================================
# Cross-layer precedence — the personal bit (#1046, refs #1154)
# ======================================================================


def test_local_allow_beats_project_ask_at_equal_specificity() -> None:
    """A persisted ``local`` allow beats an authored ``project`` ask (personal bit)."""
    ask = _rule("s", "t", Policy.AFTER_APPROVAL, "project")
    allow = _rule("s", "t", Policy.ALWAYS, "local")
    config = PermissionConfig(rules=(ask, allow))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.source == Layer("local")
    assert decision.matched_rule is allow


def test_user_ask_still_beats_project_allow_at_equal_specificity() -> None:
    """The non-personal pair is untouched: ``Policy.rank`` still decides user vs project.

    A committed repo config must not downgrade the user's own global ``ask``.
    """
    ask = _rule("s", "t", Policy.AFTER_APPROVAL, "user")
    allow = _rule("s", "t", Policy.ALWAYS, "project")
    config = PermissionConfig(rules=(ask, allow))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.source == Layer("user")
    assert decision.matched_rule is ask


def test_local_allow_loses_to_project_never_at_equal_specificity() -> None:
    """The never bit sits above the personal bit: a local allow cannot shadow a deny."""
    never = _rule("s", "t", Policy.NEVER, "project")
    allow = _rule("s", "t", Policy.ALWAYS, "local")
    config = PermissionConfig(rules=(never, allow))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Layer("project")
    assert decision.matched_rule is never


def test_broad_local_allow_loses_to_specific_project_never() -> None:
    """Specificity stays primary: a broad local allow loses to a specific never."""
    never = _rule("s", "t", Policy.NEVER, "project")
    allow = _rule("s", WILDCARD, Policy.ALWAYS, "local")
    config = PermissionConfig(rules=(never, allow))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.matched_rule is never


def test_broad_local_allow_loses_to_specific_project_ask() -> None:
    """Specificity stays primary: a broad local allow loses to a specific ask."""
    ask = _rule("s", "t", Policy.AFTER_APPROVAL, "project")
    allow = _rule("s", WILDCARD, Policy.ALWAYS, "local")
    config = PermissionConfig(rules=(ask, allow))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.AFTER_APPROVAL
    assert decision.matched_rule is ask


def test_specific_local_always_beats_broad_project_never() -> None:
    """§5 carve-out survives: a more specific ``always`` beats a broader ``never``."""
    never = _rule("s", WILDCARD, Policy.NEVER, "project")
    allow = _rule("s", "t", Policy.ALWAYS, "local")
    config = PermissionConfig(rules=(never, allow))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.ALWAYS
    assert decision.matched_rule is allow


def test_user_never_beats_local_allow_at_equal_specificity() -> None:
    """The fail-closed bound is layer-direction-agnostic: a user never beats a local allow."""
    never = _rule("s", "t", Policy.NEVER, "user")
    allow = _rule("s", "t", Policy.ALWAYS, "local")
    config = PermissionConfig(rules=(never, allow))

    decision = resolve("mcp__s__t", None, None, config)

    assert decision.policy is Policy.NEVER
    assert decision.source == Layer("user")
    assert decision.matched_rule is never
