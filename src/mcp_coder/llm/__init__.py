"""LLM functionality - provider interfaces, formatting, and session management.

Responsibility:
    One interface over Claude Code CLI (primary), Copilot CLI and LangChain.
    Owns streaming, response formatting, session storage and logging of LLM
    calls. Provider specifics stay in `llm.providers`.

Not here:
    - prompt templates → `prompts` / `prompt_manager`
    - subprocess primitives → `utils.subprocess_runner`
"""

from mcp_coder.llm.interface import prompt_llm
from mcp_coder.llm.serialization import (
    deserialize_llm_response,
    from_json_string,
    serialize_llm_response,
    to_json_string,
)
from mcp_coder.llm.types import (
    LLM_RESPONSE_VERSION,
    LLMResponseDict,
    ResponseAssembler,
    StreamEvent,
    UsageInfo,
)

__all__ = [
    "prompt_llm",
    "serialize_llm_response",
    "deserialize_llm_response",
    "to_json_string",
    "from_json_string",
    "LLMResponseDict",
    "LLM_RESPONSE_VERSION",
    "ResponseAssembler",
    "StreamEvent",
    "UsageInfo",
]
