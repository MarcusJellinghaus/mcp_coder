"""Prompt loading and configuration for LLM system/project prompts.

Responsibility:
    The shipped prompt files, and loading of the system and project prompts
    configured in `pyproject.toml` (with the shipped defaults as fallback).

Not here:
    - looking up a template by name → `prompt_manager`
    - sending prompts → `llm`
"""
