"""Interactive terminal chat for LLM-assisted coding (the iCoder TUI).

Responsibility:
    The interactive terminal chat. Logic lives in the Textual-free
    `icoder.core`; the UI is a thin shell over it, which keeps it testable.

Not here:
    - LLM providers and streaming → `llm`
    - branch info → `services`
"""
