"""LangChain provider package.

Entry point for the LangChain provider. Supports OpenAI, Gemini, and Anthropic backends.
All LangChain library imports are deferred to the backend modules so that
importing this package does not fail when langchain is not installed.
"""

from ._entry import ask_langchain, ask_langchain_stream

__all__ = ["ask_langchain", "ask_langchain_stream"]
