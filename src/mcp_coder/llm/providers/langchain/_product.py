"""Product-specific user-facing texts of the LangChain model layer.

The only model-layer module a downstream copy (agent-workbench) replaces.
Keep every other model-layer module free of product names.

The extra specs live here as bare specs; callers format them:
``Install with: pip install "<spec>"`` in exception messages and
``pip install "<spec>"`` in verify rows. The double quotes keep the
command working in ``cmd.exe``.
"""

BACKEND_EXTRAS: dict[str, str] = {
    "openai": "mcp-coder[langchain-openai]",
    "gemini": "mcp-coder[langchain-gemini]",
    "anthropic": "mcp-coder[langchain-anthropic]",
    "ollama": "mcp-coder[langchain-ollama]",
}
BASE_EXTRA = "mcp-coder[langchain-base]"
CONFIG_SECTION = "[llm.langchain]"
PRODUCT_NAME = "mcp-coder"
