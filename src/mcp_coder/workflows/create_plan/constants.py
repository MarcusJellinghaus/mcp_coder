"""Constants shared by the create_plan workflow modules."""

# create-plan failure taxonomy: reason string -> label ID in labels.json.
# Includes the non-LLM ``prereq`` reason alongside the shared LLM reasons
# (``timeout`` / ``mcp_unavailable``) produced by ``llm_failure_reason``.
# Other reasons (e.g. ``auth``) fall back to ``planning_failed``.
FAILURE_LABELS: dict[str, str] = {
    "general": "planning_failed",
    "timeout": "planning_llm_timeout",
    "mcp_unavailable": "planning_mcp",
    "prereq": "planning_prereq_failed",
}

# Names the plan commit and opens each step's console section.
PLAN_CREATION_LABEL = "Plan creation"
